import { useCallback, useEffect, useRef, useState } from "react";
import { GoogleGenAI, Modality, Type } from "@google/genai";

import {
  createLiveToken,
  submitAnswer,
  uploadVoiceClip,
  type Language,
  type NextQuestion,
  type VoiceClip,
} from "../lib/api";
import { floatToPcm16, pcm16ToBase64 } from "../lib/audio";
import type { Messages } from "../i18n";

interface Props {
  sessionId: string;
  language: Language;
  text: Messages;
  enabled: boolean;
  questionText: string | null;
  onAnswer: (fact: string, value: string, nextQuestion: NextQuestion) => void;
}

type LiveSession = Awaited<ReturnType<GoogleGenAI["live"]["connect"]>>;
type RecordValue = string | number | boolean;

const FACTS = [
  "sector",
  "weekly_hours",
  "overtime_hours_month",
  "claimed_amount",
  "months_unpaid",
  "contribution_paid_amount",
  "epf_paid_by_employer",
  "etf_paid_by_employer",
  "issue_summary",
];

const DECLARATION = {
  name: "record_answer",
  description: "Save one fact the worker has stated. Call it only for something the worker actually said. Do not guess.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      fact: { type: Type.STRING, enum: FACTS },
      value: { type: Type.STRING, description: "The worker's answer as a number, yes/no, short word, or brief issue description." },
    },
    required: ["fact", "value"],
  },
};

const LANGUAGE_NAME: Record<Language, string> = { en: "English", si: "Sinhala", ta: "Tamil" };

function objectValue(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null ? value as Record<string, unknown> : null;
}

function textValue(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function systemInstruction(language: Language): string {
  const languageName = LANGUAGE_NAME[language];
  return `You are a careful assistant helping a Sri Lankan worker prepare a labour complaint. Speak in ${languageName}. Ask one short question at a time. Never ask for a name, NIC number, phone number, or address. Do not decide legal outcomes or calculate entitlements. Use record_answer only for a whitelisted fact the worker explicitly stated; never guess. Explain that an officer reviews the case.`;
}

function decodeAudio(data: string): Int16Array {
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2));
}

export default function LiveVoice({
  sessionId,
  language,
  text,
  enabled,
  questionText,
  onAnswer,
}: Props) {
  const [active, setActive] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [transcript, setTranscript] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [clipState, setClipState] = useState<"idle" | "recording" | "sending">("idle");
  const sessionRef = useRef<LiveSession | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const contextRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const processorRef = useRef<AudioWorkletNode | null>(null);
  const muteRef = useRef<GainNode | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const clipStreamRef = useRef<MediaStream | null>(null);
  const clipChunksRef = useRef<Blob[]>([]);
  const nextPlaybackTime = useRef(0);

  function appendTranscript(line: string) {
    setTranscript((current) => [...current.slice(-7), line]);
  }

  function playAudio(data: string) {
    const context = contextRef.current;
    if (!context) return;
    const pcm = decodeAudio(data);
    if (pcm.length === 0) return;
    const buffer = context.createBuffer(1, pcm.length, 24000);
    const channel = buffer.getChannelData(0);
    for (let index = 0; index < pcm.length; index += 1) channel[index] = pcm[index] / 32768;
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const startAt = Math.max(context.currentTime, nextPlaybackTime.current);
    source.start(startAt);
    nextPlaybackTime.current = startAt + buffer.duration;
  }

  async function handleMessage(message: unknown) {
    const root = objectValue(message);
    const serverContent = objectValue(root?.serverContent);
    const input = objectValue(serverContent?.inputTranscription);
    const output = objectValue(serverContent?.outputTranscription);
    const inputText = textValue(input?.text);
    const outputText = textValue(output?.text);
    if (inputText) appendTranscript(`${text.speakerYou}: ${inputText}`);
    if (outputText) appendTranscript(`${text.speakerAssistant}: ${outputText}`);

    const modelTurn = objectValue(serverContent?.modelTurn);
    if (Array.isArray(modelTurn?.parts)) {
      for (const item of modelTurn.parts) {
        const part = objectValue(item);
        const inlineData = objectValue(part?.inlineData);
        const data = textValue(inlineData?.data);
        if (data) playAudio(data);
      }
    }

    const toolCall = objectValue(root?.toolCall);
    const calls = Array.isArray(toolCall?.functionCalls) ? toolCall.functionCalls : [];
    if (calls.length === 0) return;
    const responses: Array<{ id?: string; name: string; response: Record<string, unknown> }> = [];
    let upcomingQuestion: NextQuestion | null = null;
    for (const item of calls) {
      const call = objectValue(item);
      const name = textValue(call?.name);
      const id = textValue(call?.id) ?? undefined;
      const args = objectValue(call?.args);
      const fact = textValue(args?.fact);
      const rawValue = args?.value;
      const value: RecordValue | null =
        typeof rawValue === "string" || typeof rawValue === "number" || typeof rawValue === "boolean"
          ? rawValue
          : null;
      if (name !== "record_answer" || !fact || !FACTS.includes(fact) || value === null) {
        if (name) responses.push({ id, name, response: { ok: false, error: "Invalid or unsupported answer." } });
        continue;
      }
      try {
        const result = await submitAnswer(sessionId, fact, value);
        const saved = result.facts[fact];
        onAnswer(fact, String(saved), result.next_question);
        upcomingQuestion = result.next_question;
        responses.push({ id, name, response: { ok: true, fact, value: saved } });
      } catch (reason) {
        const messageText = reason instanceof Error ? reason.message : "Answer could not be saved.";
        setError(messageText);
        responses.push({ id, name, response: { ok: false, error: messageText } });
      }
    }
    const session = sessionRef.current;
    session?.sendToolResponse({ functionResponses: responses });
    if (upcomingQuestion) {
      const nextPrompt =
        upcomingQuestion.question && !upcomingQuestion.done
          ? `Ask the worker this next question in ${LANGUAGE_NAME[language]}: ${upcomingQuestion.question[language]}`
          : "The required intake questions are complete. Tell the worker they can continue using the screen to prepare the case.";
      session?.sendRealtimeInput({ text: nextPrompt });
    }
  }

  const stopAudioResources = useCallback(async () => {
    processorRef.current?.disconnect();
    sourceRef.current?.disconnect();
    muteRef.current?.disconnect();
    processorRef.current = null;
    sourceRef.current = null;
    muteRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    const context = contextRef.current;
    contextRef.current = null;
    if (context && context.state !== "closed") await context.close();
  }, []);

  const stopVoice = useCallback(async () => {
    const session = sessionRef.current;
    sessionRef.current = null;
    session?.close();
    await stopAudioResources();
    setActive(false);
    setConnecting(false);
  }, [stopAudioResources]);

  const releaseClipResources = useCallback(() => {
    clipStreamRef.current?.getTracks().forEach((track) => track.stop());
    clipStreamRef.current = null;
    recorderRef.current = null;
    clipChunksRef.current = [];
  }, []);

  function cancelClip() {
    const recorder = recorderRef.current;
    if (recorder) recorder.onstop = null;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    releaseClipResources();
    setClipState("idle");
  }

  /** Post the heard facts in order, retrying the ones the intake rejected. */
  async function applyClipFacts(facts: VoiceClip["facts"]) {
    let pending = [...facts];
    let nextQuestion: NextQuestion | null = null;
    let lastError = "";
    while (pending.length > 0) {
      const rejected: VoiceClip["facts"] = [];
      let progressed = false;
      for (const item of pending) {
        try {
          const result = await submitAnswer(sessionId, item.fact, item.value);
          nextQuestion = result.next_question;
          onAnswer(item.fact, String(result.facts[item.fact]), result.next_question);
          progressed = true;
        } catch (reason) {
          lastError = reason instanceof Error ? reason.message : "";
          rejected.push(item);
        }
      }
      if (!progressed) break;
      pending = rejected;
    }
    if (pending.length > 0) setError(lastError || text.clipEmpty);
    return nextQuestion;
  }

  async function finishClip(mimeType: string) {
    const blob = new Blob(clipChunksRef.current, { type: mimeType });
    releaseClipResources();
    if (blob.size === 0) {
      setError(text.clipEmpty);
      setClipState("idle");
      return;
    }
    setClipState("sending");
    try {
      const clip = await uploadVoiceClip(sessionId, blob);
      if (clip.transcript) appendTranscript(`${text.speakerYou}: ${clip.transcript}`);
      if (clip.facts.length === 0) {
        setError(text.clipEmpty);
        return;
      }
      await applyClipFacts(clip.facts);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : text.clipEmpty);
    } finally {
      setClipState("idle");
    }
  }

  async function startClip() {
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        throw new Error("Recording is not available in this browser.");
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      clipStreamRef.current = stream;
      const preferred = ["audio/webm", "audio/ogg", "audio/mp4"].find((type) =>
        MediaRecorder.isTypeSupported(type),
      );
      const recorder = new MediaRecorder(stream, preferred ? { mimeType: preferred } : undefined);
      clipChunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) clipChunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        void finishClip(recorder.mimeType || preferred || "audio/webm");
      };
      recorderRef.current = recorder;
      recorder.start();
      setClipState("recording");
    } catch (reason) {
      releaseClipResources();
      setError(
        reason instanceof Error ? reason.message : "Recording is not available in this browser.",
      );
    }
  }

  function stopClip() {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === "inactive") {
      setClipState("idle");
      return;
    }
    recorder.stop();
  }

  async function startVoice() {
    setConnecting(true);
    setError("");
    setTranscript([]);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Microphone access is not available in this browser.");
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
      streamRef.current = stream;
      const token = await createLiveToken(language);
      const context = new AudioContext();
      contextRef.current = context;
      await context.audioWorklet.addModule("/pcm-capture-worklet.js");
      const source = context.createMediaStreamSource(stream);
      const processor = new AudioWorkletNode(context, "pcm-capture-processor");
      const mute = context.createGain();
      mute.gain.value = 0;
      source.connect(processor);
      processor.connect(mute);
      mute.connect(context.destination);
      sourceRef.current = source;
      processorRef.current = processor;
      muteRef.current = mute;
      const ai = new GoogleGenAI({
        apiKey: token.token,
        httpOptions: { apiVersion: "v1beta" },
      });
      const session = await ai.live.connect({
        model: token.model,
        config: {
          responseModalities: [Modality.AUDIO],
          systemInstruction: systemInstruction(language),
          sessionResumption: {},
          inputAudioTranscription: {},
          outputAudioTranscription: {},
          tools: [{ functionDeclarations: [DECLARATION] }],
        },
        callbacks: {
          onopen: () => setActive(true),
          onmessage: (message) => { void handleMessage(message); },
          onerror: () => {
            setError("Voice connection failed. Check your connection and try again.");
            void stopVoice();
          },
          onclose: () => {
            setActive(false);
            void stopAudioResources();
          },
        },
      });
      sessionRef.current = session;
      processor.port.onmessage = (event: MessageEvent<ArrayBuffer>) => {
        const samples = new Float32Array(event.data);
        const pcm = floatToPcm16(samples, context.sampleRate);
        if (pcm.length > 0) {
          session.sendRealtimeInput({
            audio: { data: pcm16ToBase64(pcm), mimeType: "audio/pcm;rate=16000" },
          });
        }
      };
      session.sendRealtimeInput({
        text: questionText
          ? `Ask the worker this question in ${LANGUAGE_NAME[language]}: ${questionText}`
          : "The worker selected an issue that needs no intake questions. Ask them to continue on the screen.",
      });
      setActive(true);
    } catch (reason) {
      await stopVoice();
      setError(reason instanceof Error ? reason.message : "Could not start voice assistance.");
    } finally {
      setConnecting(false);
    }
  }

  useEffect(() => {
    if (!enabled) {
      cancelClip();
      void stopVoice();
    }
  }, [enabled, stopVoice]);

  useEffect(() => () => {
    sessionRef.current?.close();
    sessionRef.current = null;
    cancelClip();
    void stopAudioResources();
  }, [stopAudioResources]);

  return (
    <section className="voice-panel">
      <div className="voice-panel-heading">
        <div>
          <strong>{text.voice}</strong>
          <p>{text.voiceHelp}</p>
        </div>
        <button
          className={active ? "voice-button active" : "voice-button"}
          disabled={connecting}
          onClick={() => active ? void stopVoice() : void startVoice()}
        >
          {connecting ? text.voiceConnecting : active ? text.stopVoice : text.startVoice}
        </button>
      </div>
      {!active && (
        <div className="voice-clip">
          <button
            className="voice-button"
            disabled={clipState === "sending" || connecting}
            onClick={() => (clipState === "recording" ? stopClip() : void startClip())}
          >
            {clipState === "recording"
              ? text.stopClip
              : clipState === "sending"
                ? text.clipSending
                : text.recordClip}
          </button>
          <small>{text.clipHelp}</small>
        </div>
      )}
      {transcript.length > 0 && (
        <div className="voice-transcript" aria-live="polite">
          <strong>{text.transcript}</strong>
          {transcript.map((line, index) => <p key={`${index}-${line}`}>{line}</p>)}
        </div>
      )}
      {error && <p className="error-message" role="alert">{error}</p>}
    </section>
  );
}
