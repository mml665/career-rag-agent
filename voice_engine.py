"""语音面试引擎：基于 DashScope qwen3.5-omni-plus 的全模态能力。

已实测能力（2026-12，北京地域兼容模式）：
- 音频输入：input_audio.data 必须是 "data:audio/wav;base64,..." 格式
- 音频输出：流式响应中位于 delta.model_extra["audio"]["data"]（Base64 WAV）
- 文本输出：delta.content
- 必须 stream=True 才会有音频

设计：LLM 不可用时返回空结果，前端自动降级为文字作答。
"""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import dataclass, field

DEFAULT_VOICE_MODEL = "qwen3.5-omni-plus"
DEFAULT_ASR_MODEL = "qwen-audio-3.1-asr-flash-streaming"
DEFAULT_VOICE = "Tina"
DATA_URI_PREFIX = "data:audio/wav;base64,"
_ASR_CHUNK_BYTES = 9600  # 320 帧 @16k 16bit 单声道


@dataclass
class VoiceResult:
    text: str = ""
    audio_base64: str = ""
    audio_format: str = "wav"
    chunks: int = 0

    @property
    def has_audio(self) -> bool:
        return bool(self.audio_base64)


def make_data_uri(raw: bytes, fmt: str = "wav") -> str:
    """把音频字节转成 data URI。"""
    mime = "audio/wav" if fmt == "wav" else f"audio/{fmt}"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


class VoiceEngine:
    """Omni 语音引擎。client 可注入用于离线测试。"""

    def __init__(self, client=None, model: str = ""):
        self._client = client
        requested = model or os.getenv("OMNI_MODEL", DEFAULT_VOICE_MODEL)
        self._model = self._resolve_model(requested)
        self._voice = os.getenv("OMNI_VOICE", DEFAULT_VOICE)

    @staticmethod
    def _resolve_model(requested: str) -> str:
        """Realtime 协议模型不支持 HTTP chat completions，自动回退到已验证可用的 Omni 模型。"""
        if "realtime" in requested.lower():
            fallback = "qwen3.5-omni-plus"
            logging.getLogger(__name__).warning(
                "语音模型 %s 为 Realtime WebSocket 协议专用，不支持 HTTP 调用，已回退到 %s。"
                "如需使用 Realtime 实时语音请另行实现 WebSocket 通道。",
                requested,
                fallback,
            )
            return fallback
        return requested

    def _get_client(self):
        if self._client is not None:
            return self._client
        from openai import OpenAI

        self._client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_API_KEY", ""),
            base_url=os.getenv("DASHSCOPE_BASE_URL")
            or "https://dashscope.aliyuncs.com/compatible-mode/v1",
            timeout=90,
        )
        return self._client

    def ask(
        self,
        question: str,
        audio_data_uri: str = "",
        audio_format: str = "wav",
        with_audio: bool = True,
        system_prompt: str = "",
    ) -> VoiceResult:
        """发送文本问题（可附语音回答），返回文字 + 可选的语音回复。"""
        content = []
        if audio_data_uri:
            content.append(
                {
                    "type": "input_audio",
                    "input_audio": {
                        "data": audio_data_uri,
                        "format": audio_format,
                    },
                }
            )
        content.append({"type": "text", "text": question})

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": content})

        kwargs = {
            "model": self._model,
            "messages": messages,
            "stream": True,
        }
        if with_audio:
            kwargs["modalities"] = ["text", "audio"]
            kwargs["audio"] = {"voice": self._voice, "format": "wav"}
        else:
            kwargs["modalities"] = ["text"]

        try:
            stream = self._get_client().chat.completions.create(**kwargs)
        except Exception:
            return VoiceResult()

        text_parts: list[str] = []
        audio_parts: list[str] = []
        chunks = 0
        try:
            for chunk in stream:
                choice = chunk.choices[0] if chunk.choices else None
                delta = getattr(choice, "delta", None) if choice else None
                if not delta:
                    continue
                if getattr(delta, "content", None):
                    text_parts.append(delta.content)
                extra = getattr(delta, "model_extra", None) or {}
                audio = extra.get("audio") if isinstance(extra, dict) else None
                if isinstance(audio, dict) and audio.get("data"):
                    audio_parts.append(audio["data"])
                    chunks += 1
        except Exception:
            # 流中断：返回已收到的部分
            pass

        return VoiceResult(
            text="".join(text_parts).strip(),
            audio_base64="".join(audio_parts),
            chunks=chunks,
        )

    def transcribe(self, audio_data_uri: str, prompt: str = "请转写这段面试回答的原始文字") -> str:
        """语音转文字：优先走 ASR 流式识别模型，失败时回退 Omni 全模态。"""
        asr_model = os.getenv("ASR_MODEL", DEFAULT_ASR_MODEL)
        mime = audio_data_uri.split(";")[0].split(":")[1] if ":" in audio_data_uri else ""
        if asr_model and mime != "audio/webm":
            raw = self._decode_data_uri(audio_data_uri)
            if raw:
                text = self._transcribe_asr(raw, mime=mime, model=asr_model)
                if text:
                    return text
        return self._transcribe_omni(audio_data_uri, prompt)

    @staticmethod
    def _decode_data_uri(data_uri: str) -> bytes:
        try:
            payload = data_uri.split(",", 1)[1]
            return base64.b64decode(payload)
        except Exception:
            return b""

    @staticmethod
    def _asr_format(mime: str) -> str:
        """从 data URI 的 MIME 推断 DashScope ASR 的音频格式。"""
        mapping = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/mpeg": "mp3", "audio/mp3": "mp3"}
        return mapping.get(mime, "wav")

    def _transcribe_asr(self, raw: bytes, mime: str, model: str) -> str:
        """DashScope 原生 WebSocket 流式识别（qwen-audio-3.1-asr-* 专用协议）。"""
        try:
            import time

            from dashscope.audio.asr import Recognition, RecognitionCallback

            texts: list[str] = []

            class _CB(RecognitionCallback):
                def on_open(self):
                    pass

                def on_close(self):
                    pass

                def on_complete(self):
                    pass

                def on_error(self, message):
                    logging.getLogger(__name__).warning(
                        "ASR 识别失败：%s %s",
                        getattr(message, "code", "?"),
                        getattr(message, "message", ""),
                    )

                def on_event(self, result):
                    sentence = result.get_sentence()
                    if not sentence:
                        return
                    items = sentence if isinstance(sentence, list) else [sentence]
                    for item in items:
                        text = (item or {}).get("text", "")
                        # 只收完整句（有结束时间），避免中间结果重复
                        if text and (item or {}).get("end_time") is not None:
                            texts.append(text)

            rec = Recognition(
                model=model,
                format=self._asr_format(mime),
                sample_rate=16000,
                api_key=os.getenv("DASHSCOPE_API_KEY") or "",
                callback=_CB(),
            )
            rec.start()
            for i in range(0, len(raw), _ASR_CHUNK_BYTES):
                rec.send_audio_frame(raw[i : i + _ASR_CHUNK_BYTES])
                time.sleep(0.01)
            time.sleep(1.0)
            rec.stop()
            time.sleep(0.5)
            return "".join(texts).strip()
        except ImportError:
            logging.getLogger(__name__).warning("未安装 dashscope SDK，ASR 不可用，回退 Omni 转写。")
            return ""
        except Exception as exc:
            logging.getLogger(__name__).warning("ASR 通道异常，回退 Omni 转写：%s", exc)
            return ""

    def _transcribe_omni(self, audio_data_uri: str, prompt: str) -> str:
        """Omni 全模态兜底转写。"""
        result = self.ask(prompt, audio_data_uri=audio_data_uri, with_audio=False)
        return result.text
