import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";

interface SpeechRecognitionEventLike {
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript: string };
    };
  };
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function encodeWavFromFloat32(samples: Float32Array, sampleRate: number): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };
  writeString(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

export function useVoice(onTranscript: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [interimText, setInterimText] = useState("");
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [voiceMode, setVoiceMode] = useState<"web-speech" | "backend-wav">("web-speech");
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Float32Array[]>([]);
  const manualStopRef = useRef(false);

  const webSpeechSupported =
    typeof window !== "undefined" &&
    ("SpeechRecognition" in window || "webkitSpeechRecognition" in window);

  useEffect(() => {
    setVoiceMode(webSpeechSupported ? "web-speech" : "backend-wav");
  }, [webSpeechSupported]);

  const speak = useCallback(
    (text: string) => {
      if (!ttsEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) {
        return;
      }
      window.speechSynthesis.cancel();
      const clean = text
        .replace(/```[\s\S]*?```/g, "Code block output.")
        .replace(/[*`#>_]/g, "")
        .slice(0, 500);
      const utter = new SpeechSynthesisUtterance(clean);
      utter.rate = 1.04;
      utter.pitch = 0.96;
      utter.onstart = () => setSpeaking(true);
      utter.onend = () => setSpeaking(false);
      utter.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(utter);
    },
    [ttsEnabled]
  );

  const stopSpeaking = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }, []);

  const startBackendWavRecording = useCallback(async (noticeOverride?: string) => {
    if (typeof window !== "undefined" && !window.isSecureContext) {
      setVoiceNotice(
        "Microphone blocked on non-HTTPS LAN URL. Open on localhost or use an HTTPS tunnel (Tailscale/Cloudflare/ngrok)."
      );
      setListening(false);
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setVoiceNotice("Microphone API unavailable in this browser.");
      setListening(false);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0;

      chunksRef.current = [];
      processor.onaudioprocess = (e) => {
        chunksRef.current.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(ctx.destination);

      streamRef.current = stream;
      audioCtxRef.current = ctx;
      setListening(true);
      setInterimText("Recording audio... tap Mic again when done.");
      if (noticeOverride) {
        setVoiceNotice(noticeOverride);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setVoiceNotice(`Microphone error: ${msg}. Check browser mic permissions.`);
      setListening(false);
    }
  }, []);

  const stopAudioCapture = useCallback(async () => {
    manualStopRef.current = true;
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }

    if (audioCtxRef.current && streamRef.current) {
      const sampleRate = audioCtxRef.current.sampleRate;
      const chunks = chunksRef.current;
      chunksRef.current = [];
      streamRef.current.getTracks().forEach((t) => t.stop());
      await audioCtxRef.current.close();
      audioCtxRef.current = null;
      streamRef.current = null;

      if (chunks.length > 0) {
        const total = chunks.reduce((acc, c) => acc + c.length, 0);
        const merged = new Float32Array(total);
        let offset = 0;
        for (const c of chunks) {
          merged.set(c, offset);
          offset += c.length;
        }
        const wav = encodeWavFromFloat32(merged, sampleRate);
        setInterimText("Transcribing via JARVIS backend...");
        try {
          const res = await api.transcribeAudio(wav, "command.wav");
          if (res.text) {
            onTranscript(res.text);
            setVoiceNotice(null);
          } else {
            setVoiceNotice(res.error || res.warning || "No speech detected.");
          }
        } catch (err) {
          setVoiceNotice(`Backend transcription failed: ${err}`);
        } finally {
          setInterimText("");
        }
      }
    }
    setListening(false);
  }, [onTranscript]);

  const startListening = useCallback(async () => {
    manualStopRef.current = false;
    setVoiceNotice(null);

    if (voiceMode === "web-speech" && webSpeechSupported) {
      const Ctor =
        (window as unknown as Record<string, new () => SpeechRecognitionLike>)
          .SpeechRecognition ||
        (window as unknown as Record<string, new () => SpeechRecognitionLike>)
          .webkitSpeechRecognition;

      const rec = new Ctor();
      rec.lang = "en-US";
      rec.continuous = false;
      rec.interimResults = true;

      let finalTranscript = "";
      let fellBack = false;

      rec.onresult = (event) => {
        let interim = "";
        for (let i = 0; i < event.results.length; i++) {
          const piece = event.results[i][0].transcript;
          if (event.results[i].isFinal) {
            finalTranscript += piece + " ";
          } else {
            interim += piece;
          }
        }
        setInterimText((finalTranscript + interim).trim());
      };

      rec.onerror = (ev) => {
        recognitionRef.current = null;
        if (ev.error === "aborted" && manualStopRef.current) {
          setListening(false);
          return;
        }
        if (
          ev.error === "network" ||
          ev.error === "service-not-allowed" ||
          ev.error === "language-not-supported"
        ) {
          // Automatically fall back to backend WAV recording!
          fellBack = true;
          setVoiceMode("backend-wav");
          setInterimText("");
          void startBackendWavRecording(
            `Browser speech service (${ev.error}) unavailable — switched to Backend WAV mode. Speak now and tap Mic again to send.`
          );
          return;
        }

        const friendly: Record<string, string> = {
          "not-allowed":
            "Microphone permission denied. Allow microphone access in browser site settings.",
          "audio-capture":
            "No microphone device detected. Connect or enable a microphone in Windows sound settings.",
          "no-speech": "No speech heard. Tap Mic and speak closer to your microphone.",
        };
        setVoiceNotice(friendly[ev.error] || `Voice recognition error: ${ev.error}`);
        setInterimText("");
        setListening(false);
      };

      rec.onend = () => {
        if (fellBack) return;
        const text = finalTranscript.trim();
        setInterimText("");
        setListening(false);
        recognitionRef.current = null;
        if (text) {
          onTranscript(text);
        }
      };

      try {
        recognitionRef.current = rec;
        setListening(true);
        rec.start();
      } catch (err) {
        recognitionRef.current = null;
        setVoiceMode("backend-wav");
        await startBackendWavRecording(
          `Switched to Backend WAV recording (${err}). Speak now and tap Mic again to send.`
        );
      }
      return;
    }

    await startBackendWavRecording();
  }, [onTranscript, startBackendWavRecording, voiceMode, webSpeechSupported]);

  const toggleListening = useCallback(() => {
    if (listening) {
      void stopAudioCapture();
    } else {
      void startListening();
    }
  }, [listening, startListening, stopAudioCapture]);

  return {
    listening,
    speaking,
    interimText,
    ttsEnabled,
    setTtsEnabled,
    voiceMode,
    setVoiceMode,
    webSpeechSupported,
    voiceNotice,
    toggleListening,
    speak,
    stopSpeaking,
  };
}
