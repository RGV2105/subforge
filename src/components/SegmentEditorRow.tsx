import { useRef } from "react";
import { Scissors, ArrowDownToLine } from "lucide-react";
import { SegmentInfo } from "@/utils/api";

interface Props {
  segment: SegmentInfo;
  isLast: boolean;
  showTranslation: boolean;
  onTextChange: (id: number, text: string) => void;
  onTranslatedChange: (id: number, text: string) => void;
  onFocus: () => void;
  onMergeWithNext: (id: number) => void;
  onSplit: (id: number, splitIndex: number) => void;
}

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = (seconds % 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

export default function SegmentEditorRow({
  segment,
  isLast,
  showTranslation,
  onTextChange,
  onTranslatedChange,
  onFocus,
  onMergeWithNext,
  onSplit,
}: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  function handleSplitClick() {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const splitIndex = textarea.selectionStart;
    if (splitIndex <= 0 || splitIndex >= segment.text_original.length) {
      alert("Coloca el cursor dentro del texto (no al principio ni al final) para dividir ahí.");
      return;
    }
    onSplit(segment.id, splitIndex);
  }

  return (
    <div className={`group flex gap-3 px-3 py-2.5 ${segment.is_manually_edited ? "bg-accent/5" : ""}`}>
      <div className="w-20 shrink-0 pt-1.5 text-xs text-slate-500 tabular-nums">
        {formatTime(segment.start_time)}
        <br />
        {formatTime(segment.end_time)}
      </div>

      <div className="flex-1 flex gap-2">
        <textarea
          ref={textareaRef}
          value={segment.text_original}
          onChange={(e) => onTextChange(segment.id, e.target.value)}
          onFocus={onFocus}
          rows={2}
          placeholder="Original"
          className="flex-1 resize-none rounded-md border border-transparent bg-transparent px-2 py-1 text-sm text-slate-200 hover:border-surface-border focus:border-accent focus:bg-surface focus:outline-none transition-colors"
        />

        {showTranslation && (
          <textarea
            value={segment.text_translated ?? ""}
            onChange={(e) => onTranslatedChange(segment.id, e.target.value)}
            onFocus={onFocus}
            rows={2}
            placeholder="Sin traducir"
            className="flex-1 resize-none rounded-md border border-transparent bg-transparent px-2 py-1 text-sm text-slate-300 italic hover:border-surface-border focus:border-accent focus:bg-surface focus:not-italic focus:outline-none transition-colors placeholder:not-italic placeholder:text-slate-600"
          />
        )}
      </div>

      <div className="flex shrink-0 flex-col gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
        <button
          onClick={handleSplitClick}
          title="Dividir en la posición del cursor"
          className="rounded p-1 text-slate-500 hover:text-slate-200 hover:bg-surface-raised"
        >
          <Scissors size={13} />
        </button>
        {!isLast && (
          <button
            onClick={() => onMergeWithNext(segment.id)}
            title="Unir con la siguiente línea"
            className="rounded p-1 text-slate-500 hover:text-slate-200 hover:bg-surface-raised"
          >
            <ArrowDownToLine size={13} />
          </button>
        )}
      </div>
    </div>
  );
}
