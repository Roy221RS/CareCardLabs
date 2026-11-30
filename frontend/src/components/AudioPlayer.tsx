import { useEffect, useRef, useState } from "react";
import { Volume2 } from "lucide-react";
import { careCardAudioUrl } from "../api/client";
import type { CareCard } from "../lib/api-types";
import { careCardSpeechText, speechLanguage } from "../lib/careCardSpeech";

export function AudioPlayer({
  careCardId,
  card,
  approved,
  playSignal = 0,
}: {
  careCardId: number | null;
  card: CareCard | null;
  approved: boolean;
  playSignal?: number;
}) {
  const [available, setAvailable] = useState(true);
  const [fallback, setFallback] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    setAvailable(true);
    setFallback(false);
  }, [careCardId, card]);

  const speakInBrowser = () => {
    if (!card) return;
    if (typeof speechSynthesis === "undefined") {
      setAvailable(false);
      return;
    }
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(careCardSpeechText(card));
    utterance.lang = speechLanguage(card.language);
    utterance.onerror = () => setAvailable(false);
    speechSynthesis.speak(utterance);
    setFallback(true);
  };

  useEffect(() => {
    if (playSignal > 0) {
      audioRef.current?.play().catch(speakInBrowser);
    }
    // speakInBrowser is stable enough for this signal; it only reads props.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playSignal]);

  if (!approved || !careCardId || !card || !available) return null;

  return (
    <div className="stack" style={{ gap: 8 }}>
      <audio
        ref={audioRef}
        controls
        preload="none"
        src={careCardAudioUrl(careCardId)}
        aria-label="Care card audio"
        onError={speakInBrowser}
      />
      <button className="btn btn-secondary" onClick={speakInBrowser}>
        <Volume2 size={15} aria-hidden="true" />
        {fallback ? "Replay with browser voice" : "Play with browser voice"}
      </button>
      <p className="field__hint">
        Audio is available after approval. If the provider audio is missing, the browser voice reads the card.
      </p>
    </div>
  );
}
