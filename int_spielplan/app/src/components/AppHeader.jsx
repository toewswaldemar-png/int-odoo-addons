import { useState } from "react";
import { Bell } from "lucide-react";
import BottomSheet from "@/components/BottomSheet";
import { ReminderSettings } from "@/components/Reminders";
import { Button } from "@/components/ui/button";

export default function AppHeader({ title, sub, reminders }) {
  const [open, setOpen] = useState(false);
  const on = reminders.state === "on";
  return (
    <header className="flex items-start justify-between pb-4">
      <div>
        <h1 className="text-[27px] font-semibold leading-tight tracking-tight">{title}</h1>
        {sub && <p className="text-base text-muted-foreground">{sub}</p>}
      </div>
      <Button variant="ghost" className="size-11 rounded-full" aria-label={on ? "Erinnerungen sind an" : "Erinnerungen"} onClick={() => setOpen(true)}>
        <Bell className={`size-5 ${on ? "fill-current text-primary" : ""}`} />
      </Button>
      <BottomSheet open={open} onClose={() => setOpen(false)} title="Erinnerungen">
        <ReminderSettings reminders={reminders} />
      </BottomSheet>
    </header>
  );
}
