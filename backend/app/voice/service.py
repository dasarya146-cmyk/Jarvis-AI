from __future__ import annotations

import base64
import io
from typing import Any

import httpx
import speech_recognition as sr

from app.config import ConfigManager


class VoiceService:
    """Backend speech-to-text supporting OpenAI Whisper, Gemini Audio, and WAV SpeechRecognition."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.recognizer = sr.Recognizer()

    def capabilities(self) -> dict[str, Any]:
        return {
            "browser_web_speech_recommended": True,
            "whisper_api_ready": bool(self.config.get("openai_api_key")),
            "gemini_audio_ready": bool(self.config.get("gemini_api_key")),
            "speech_recognition_installed": True,
        }

    async def transcribe_bytes(
        self, audio_bytes: bytes, filename: str = "audio.wav"
    ) -> dict[str, Any]:
        if not audio_bytes or len(audio_bytes) < 100:
            return {"text": "", "engine": "none", "warning": "Audio clip was empty."}

        # 1. OpenAI Whisper API if configured
        openai_key = self.config.get("openai_api_key", "")
        if openai_key:
            base_url = self.config.get(
                "openai_base_url", "https://api.openai.com/v1"
            ).rstrip("/")
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{base_url}/audio/transcriptions",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        files={"file": (filename, audio_bytes, "audio/wav")},
                        data={"model": "whisper-1"},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return {
                        "text": data.get("text", "").strip(),
                        "engine": "openai-whisper",
                    }
            except Exception as exc:
                # Fall through to Gemini / SpeechRecognition if Whisper fails
                whisper_err = str(exc)
        else:
            whisper_err = ""

        # 2. Google Gemini multimodal audio transcription if configured
        gemini_key = self.config.get("gemini_api_key", "")
        if gemini_key:
            configured_model = self.config.get("gemini_model", "gemini-3.5-flash")
            b64_audio = base64.b64encode(audio_bytes).decode("ascii")
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": (
                                    "Transcribe the spoken words in this audio accurately. "
                                    "Return only the transcript text, with no extra commentary."
                                )
                            },
                            {
                                "inlineData": {
                                    "mimeType": "audio/wav",
                                    "data": b64_audio,
                                }
                            },
                        ],
                    }
                ],
                "generationConfig": {"temperature": 0.0},
            }
            gemini_err = ""
            for gemini_model in dict.fromkeys(
                [configured_model, "gemini-3.5-flash", "gemini-3.8-flash", "gemini-2.5-flash"]
            ):
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{gemini_model}:generateContent"
                )
                try:
                    async with httpx.AsyncClient(timeout=30.0) as client:
                        resp = await client.post(
                            url,
                            headers={
                                "Content-Type": "application/json",
                                "X-goog-api-key": gemini_key,
                            },
                            json=payload,
                        )
                        resp.raise_for_status()
                        data = resp.json()
                    parts = (
                        (data.get("candidates") or [{}])[0]
                        .get("content", {})
                        .get("parts", [])
                    )
                    text = " ".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return {"text": text, "engine": f"gemini:{gemini_model}"}
                except Exception as exc:
                    gemini_err = f"{type(exc).__name__}: {exc}"
        else:
            gemini_err = ""

        # 3. Free SpeechRecognition WAV fallback
        try:
            with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
                audio_data = self.recognizer.record(source)
            text = self.recognizer.recognize_google(audio_data)
            return {"text": text.strip(), "engine": "speech_recognition-google"}
        except sr.UnknownValueError:
            return {
                "text": "",
                "engine": "speech_recognition",
                "warning": "Could not understand audio. Please speak clearly and try again.",
            }
        except Exception as exc:
            details = " | ".join(
                err for err in [whisper_err, gemini_err, str(exc)] if err
            )
            return {
                "text": "",
                "engine": "speech_recognition",
                "error": (
                    f"Voice transcription failed ({details}). "
                    "Tip: Configure an OpenAI or Gemini API key in Settings for reliable backend voice."
                ),
            }
