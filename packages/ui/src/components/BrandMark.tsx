import { useId } from "react";

type BrandMarkSize = "xs" | "sm" | "md" | "lg";

const BOX_CLASSES: Record<BrandMarkSize, string> = {
  xs: "w-5 h-5 rounded-full bg-indigo-600 flex items-center justify-center",
  sm: "w-7 h-7 rounded-lg bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-500/20",
  md: "w-7 h-7 rounded-full bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-500/20",
  lg: "w-12 h-12 rounded-2xl bg-indigo-600 flex items-center justify-center shadow-xl shadow-indigo-500/25",
};

const MARK_CLASSES: Record<BrandMarkSize, string> = {
  xs: "w-5 h-5 text-white",
  sm: "w-7 h-7 text-white",
  md: "w-7 h-7 text-white",
  lg: "w-12 h-12 text-white",
};

// The nine specialists' seats, on a ring of radius 14 around the Executive at
// (24, 24), starting at twelve o'clock.
const SEATS: ReadonlyArray<readonly [number, number]> = [
  [24, 10],
  [33, 13.28],
  [37.79, 21.57],
  [36.12, 31],
  [28.79, 37.16],
  [19.21, 37.16],
  [11.88, 31],
  [10.21, 21.57],
  [15, 13.28],
];

/**
 * The Council mark alone: the Executive in the middle, its nine specialists
 * seated on a ring around it. The ring breaks around each seat (a mask, so the
 * mark needs no tile behind it and works in any `currentColor`).
 *
 * `consulting` plays the Speak pulse (globals.css): the Executive in the
 * middle beats and rings ripple out from the seats, the way a voice pulses
 * while it talks. Used while the Executive is working on a reply; with
 * reduced motion it is the still mark.
 */
export function CouncilMark({
  className = "",
  consulting = false,
}: {
  className?: string;
  consulting?: boolean;
}) {
  const id = useId();
  const maskId = `council-ring-${id}`;
  const glowId = `council-glow-${id}`;
  return (
    <svg
      viewBox="0 0 48 48"
      fill="currentColor"
      className={`${consulting ? "council-consult overflow-visible " : ""}${className}`}
      aria-hidden
    >
      <mask id={maskId} maskUnits="userSpaceOnUse" x="0" y="0" width="48" height="48">
        <rect width="48" height="48" fill="#fff" />
        {SEATS.map(([x, y], i) => (
          <circle key={`m${i}`} cx={x} cy={y} r="3.8" fill="#000" />
        ))}
      </mask>
      {consulting && (
        <>
          <radialGradient id={glowId}>
            <stop offset="0" stopColor="currentColor" stopOpacity="0.55" />
            <stop offset="0.68" stopColor="currentColor" stopOpacity="0" />
          </radialGradient>
          <circle className="council-glow" cx="24" cy="24" r="26.88" fill={`url(#${glowId})`} />
          <g className="council-waves">
            {[0, 1, 2].map((i) => (
              <circle
                key={`w${i}`}
                className="council-wave"
                cx="24"
                cy="24"
                r="13.92"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                vectorEffect="non-scaling-stroke"
                style={{ animationDelay: `${i * 0.43}s` }}
              />
            ))}
          </g>
        </>
      )}
      <circle
        cx="24"
        cy="24"
        r="14"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        opacity="0.85"
        mask={`url(#${maskId})`}
      />
      {SEATS.map(([x, y], i) => (
        <circle key={`s${i}`} cx={x} cy={y} r="2.9" />
      ))}
      <circle className={consulting ? "council-core" : undefined} cx="24" cy="24" r="6" />
    </svg>
  );
}

interface BrandMarkProps {
  size?: BrandMarkSize;
  /** Play the Speak pulse, while the Executive is working on a reply. */
  consulting?: boolean;
}

export default function BrandMark({ size = "sm", consulting = false }: BrandMarkProps) {
  return (
    <div className={BOX_CLASSES[size]} aria-hidden>
      <CouncilMark className={MARK_CLASSES[size]} consulting={consulting} />
    </div>
  );
}
