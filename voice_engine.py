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
DEFAULT_VOICE = "Tina"
DATA_URI_PREFIX = "data:audio/wav;base64,"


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
        """仅做语音转文字。"""
        result = self.ask(prompt, audio_data_uri=audio_data_uri, with_audio=False)
        return result.text
