"use client";

// An on/off switch (a button with role="switch"). 40 px high so it is easy to hit.
// "labelledBy" is the id of the text that names it.

export default function Switch({
  checked,
  onChange,
  labelledBy,
  disabled,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  labelledBy: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-labelledby={labelledBy}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="inline-flex h-10 w-14 shrink-0 items-center justify-center rounded-control disabled:opacity-50"
    >
      <span
        aria-hidden="true"
        className={`relative inline-flex h-[22px] w-[38px] items-center rounded-full ${checked ? "bg-accent" : "bg-line-strong"}`}
      >
        <span className={`inline-block size-4 rounded-full bg-knob motion-safe:transition-transform ${checked ? "translate-x-[19px]" : "translate-x-[3px]"}`} />
      </span>
    </button>
  );
}
