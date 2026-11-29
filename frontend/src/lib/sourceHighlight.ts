import type { Segment } from "./api-types";

type SourceItem = { id?: string; source_segment_ids?: number[]; name?: string; brand?: string };

export function sourceSegmentIds(item: SourceItem, segments: Segment[]): number[] {
  const cited = (item.source_segment_ids ?? []).filter((id) => segments.some((segment) => segment.id === id));
  if (cited.length) return cited;
  const needle = (item.name ?? item.brand ?? "").toLowerCase();
  if (!needle) return [];
  return segments
    .filter((segment) => segment.clean_text.toLowerCase().includes(needle))
    .slice(0, 3)
    .map((segment) => segment.id);
}

export function quoteForSegments(segments: Segment[], ids: number[]): string {
  return segments
    .filter((segment) => ids.includes(segment.id))
    .map((segment) => segment.clean_text)
    .join(" ");
}
