import { useRef, useState } from "react";
import { Check, Mic, X } from "lucide-react";
import { useApp } from "../app/AppContext";
import { describeAction, parseCommand, type VoiceAction } from "../voice/commands";

type SpeechResultLike = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
type RecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechResultLike) => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};

function getRecognition(): RecognitionLike | null {
  const scope = window as unknown as {
    SpeechRecognition?: new () => RecognitionLike;
    webkitSpeechRecognition?: new () => RecognitionLike;
  };
  const Constructor = scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
  return Constructor ? new Constructor() : null;
}

export function VoiceCommandBar({
  onCommand,
  disabled = false,
  recording = false,
  placeholder = "Type a command and press Enter, e.g. next issue",
}: {
  onCommand: (action: VoiceAction) => void;
  disabled?: boolean;
  recording?: boolean;
  placeholder?: string;
}) {
  const { notify } = useApp();
  const [text, setText] = useState("");
  const [pending, setPending] = useState<VoiceAction | null>(null);
  const [listening, setListening] = useState(false);
  const recognition = useRef<RecognitionLike | null>(null);

  const apply = (action: VoiceAction) => {
    onCommand(action);
    setPending(null);
  };

  const parse = () => {
    if (recording) {
      notify("Voice commands are unavailable while recording");
      return;
    }
    const action = parseCommand(text, { recording });
    if (!action) {
      notify("Command not recognised — try the hint beside an action");
      return;
    }
    setPending(action);
    setText("");
  };

  const startListening = () => {
    if (disabled) return;
    const engine = getRecognition();
    if (!engine) {
      notify("Push-to-talk is unavailable here — type the command instead");
      return;
    }
    engine.lang = "en-IN";
    engine.continuous = false;
    engine.interimResults = false;
    engine.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript ?? "";
      setText(transcript);
    };
    engine.onerror = () => {
      setListening(false);
      notify("Microphone unavailable — type the command instead");
    };
    recognition.current = engine;
    engine.start();
    setListening(true);
  };

  const stopListening = () => {
    recognition.current?.stop();
    recognition.current = null;
    setListening(false);
  };

  return (
    <section className="card voice-card" aria-label="Voice commands">
      <div className="row-between">
        <div>
          <p className="eyebrow">Voice commands</p>
          <p className="card__body" style={{ marginTop: 4 }}>
            Commands ask before they change anything.
          </p>
        </div>
        <button
          className={`icon-btn${listening ? " btn-primary" : ""}`}
          aria-label={listening ? "Stop voice command" : "Hold to speak a command"}
          aria-pressed={listening}
          disabled={disabled}
          onPointerDown={startListening}
          onPointerUp={stopListening}
          onPointerLeave={stopListening}
        >
          <Mic size={18} aria-hidden="true" />
        </button>
      </div>
      {pending && (
        <div className="confirm-chip" role="status" style={{ marginTop: 12 }}>
          <span>{describeAction(pending)}</span>
          <button className="btn btn-primary" style={{ minHeight: 36, padding: "0 14px" }} onClick={() => apply(pending)}>
            <Check size={14} aria-hidden="true" /> Confirm
          </button>
          <button className="btn btn-quiet" style={{ minHeight: 36 }} onClick={() => setPending(null)}>
            <X size={14} aria-hidden="true" /> Cancel
          </button>
        </div>
      )}
      <div className="voice-dev" style={{ marginTop: 12 }}>
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") parse();
          }}
          placeholder={placeholder}
          aria-label="Typed command; press Enter to parse"
          disabled={disabled}
        />
        <span className="field__hint" aria-hidden="true">Enter to parse</span>
      </div>
    </section>
  );
}
