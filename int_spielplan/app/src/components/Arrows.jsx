import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function Arrows({ label, onPrev, onNext, prevLabel, nextLabel }) {
  return (
    <div className="flex items-center justify-between">
      <Button size="sm" variant="outline" aria-label={prevLabel} disabled={!onPrev} onClick={onPrev}><ChevronLeft /></Button>
      <div className="font-semibold">{label}</div>
      <Button size="sm" variant="outline" aria-label={nextLabel} disabled={!onNext} onClick={onNext}><ChevronRight /></Button>
    </div>
  );
}
