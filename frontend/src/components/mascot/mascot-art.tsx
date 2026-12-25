// The drawing of "Pebble", in a 300 x 300 box. It only draws: what it does when you point at it
// or click it is in mascot.tsx. `lookRef` lets that file move the eyes after the pointer.

import type { CSSProperties, Ref } from "react";

export type MascotState = "idle" | "thinking" | "routing" | "saved" | "conflict" | "error";
export type MascotTier = "local" | "small_cloud" | "strong_cloud";
// A look on top of the state: what Pebble does by itself or when something happened (A106).
export type MascotFace =
  | "happy" | "celebrate" | "confused" | "wave" | "drowsy" | "asleep"
  | "love" | "giggle" | "wink" | "surprised" | "spin" | "dizzy"; // after a click

const ARCS = ["M170 46 Q178 56 170 66", "M181 38 Q194 56 181 74", "M192 30 Q210 56 192 82"];
const ARCS_FOR_TIER: Record<MascotTier, number> = { local: 1, small_cloud: 2, strong_cloud: 3 };
const EYE_CENTERS = [118, 182];

const INK = "var(--mascot-ink)";
const line = { fill: "none", stroke: INK, strokeWidth: 5, strokeLinecap: "round" } as const;

function Mouth({ state, tier, face }: { state: MascotState; tier?: MascotTier; face?: MascotFace }) {
  if (face === "surprised") return <ellipse cx={150} cy={212} rx={9} ry={12} fill={INK} />;
  if (face === "dizzy") return <path d="M130 210 Q140 202 150 210 T170 210" {...line} />;
  if (face === "happy" || face === "celebrate" || face === "love" || face === "giggle" || face === "wink" || face === "spin") return <path d="M124 200 Q150 236 176 200Z" fill={INK} />;
  if (face === "confused") return <path d="M130 210 Q140 202 150 210 T170 210" {...line} />;
  if (face === "asleep") return <path d="M142 210 L158 210" {...line} />;
  if (state === "thinking") return <path d="M142 208 Q150 199 158 208 Q150 217 142 208Z" fill={INK} />;
  if (state === "saved") return <path d="M124 200 Q150 236 176 200Z" fill={INK} />;
  if (state === "conflict") return <path d="M130 210 Q140 202 150 210 T170 210" {...line} />;
  if (state === "error") return <path d="M134 216 Q150 198 166 216" {...line} />;
  if (state === "routing" && tier === "strong_cloud") return <path d="M134 210 L166 210" {...line} />;
  return <path d="M132 205 Q150 222 168 205" {...line} />;
}

function Eyes({ state, face }: { state: MascotState; face?: MascotFace }) {
  if (face === "asleep") {
    return EYE_CENTERS.map((x) => <path key={x} d={`M${x - 13} 170 Q${x} 180 ${x + 13} 170`} {...line} />);
  }
  if (face === "love") {
    return EYE_CENTERS.map((x) => (
      <path
        key={x}
        d={`M${x} 184 C${x - 24} 168 ${x - 10} 148 ${x} 162 C${x + 10} 148 ${x + 24} 168 ${x} 184Z`}
        fill="var(--mascot-core)"
        className="pebble-heart"
      />
    ));
  }
  if (face === "dizzy") {
    return EYE_CENTERS.map((x) => (
      <path key={x} d={`M${x - 10} 160 L${x + 10} 180 M${x + 10} 160 L${x - 10} 180`} {...line} />
    ));
  }
  if (face === "wink") {
    return (
      <>
        <g className="pebble-eye">
          <ellipse cx={118} cy={170} rx={10} ry={14} fill={INK} />
          <circle cx={121} cy={164} r={4} fill="var(--mascot-shine)" />
        </g>
        <path d="M168 174 Q182 160 196 174" {...line} />
      </>
    );
  }
  if (state === "saved" || face === "happy" || face === "celebrate" || face === "giggle" || face === "spin") {
    return (
      <>
        <path d="M104 176 Q118 156 132 176" {...line} />
        <path d="M168 176 Q182 156 196 176" {...line} />
      </>
    );
  }
  if (state === "error") {
    return EYE_CENTERS.map((x) => (
      <path key={x} d={`M${x - 10} 160 L${x + 10} 180 M${x + 10} 160 L${x - 10} 180`} {...line} />
    ));
  }
  return EYE_CENTERS.map((x) => (
    <g key={x} className="pebble-eye">
      <ellipse cx={x} cy={170} rx={10} ry={14} fill={INK} />
      <circle cx={x + 3} cy={164} r={4} fill="var(--mascot-shine)" />
    </g>
  ));
}

// The round badge at the top right: a check, a question mark or an exclamation mark.
function Badge({ state }: { state: MascotState }) {
  if (state !== "saved" && state !== "conflict" && state !== "error") return null;
  const fill = { saved: "var(--mascot-ok)", conflict: "var(--mascot-core)", error: "var(--mascot-bad)" }[state];
  return (
    <g>
      <circle cx={248} cy={104} r={19} fill={fill} />
      {state === "saved" ? (
        <path d="M239 104 L246 111 L258 97" {...line} />
      ) : (
        <text x={248} y={113} textAnchor="middle" fontSize={26} fontWeight={700} fill={INK}>
          {state === "conflict" ? "?" : "!"}
        </text>
      )}
    </g>
  );
}

type Props = {
  state: MascotState;
  tier?: MascotTier;
  hop: boolean;
  lookRef?: Ref<SVGGElement>;
  face?: MascotFace;
  kind?: "primary" | "avatar"; // these two do not breathe and sway all the time
  blink?: boolean;
  look?: -1 | 0 | 1;
  wiggle?: boolean;
  calm?: boolean; // animations switched off: only "thinking" moves
};

const SPARKLE = "l6 18 l18 6 l-18 6 l-6 18 l-6 -18 l-18 -6 l18 -6Z";

export default function MascotArt({ state, tier, hop, lookRef, face, kind, blink, look, wiggle, calm }: Props) {
  const arcs = state === "thinking" ? 3 : state === "routing" ? ARCS_FOR_TIER[tier ?? "local"] : 0;

  return (
    <svg
      viewBox="0 0 300 300"
      className={"pebble-figure block size-full overflow-visible"}
      data-state={state}
      data-hop={hop}
      data-face={face}
      data-life={kind}
      data-blink={blink || undefined}
      data-look={look || undefined}
      data-wiggle={wiggle || undefined}
      data-calm={calm || undefined}
      aria-hidden="true"
      focusable="false"
    >
      {/* feet stay on the ground */}
      {[112, 188].map((x) => (
        <ellipse key={x} cx={x} cy={268} rx={24} ry={10} fill="var(--mascot-foot, var(--mascot-outline))" />
      ))}

      <g className="pebble-upper">
        {/* arms, behind the body */}
        <g className="pebble-arm-left">
          <ellipse cx={48} cy={188} rx={15} ry={21} fill="var(--mascot-limb)" />
        </g>
        <g className="pebble-arm-right">
          <ellipse cx={252} cy={188} rx={15} ry={21} fill="var(--mascot-limb)" />
        </g>

        <g className="pebble-antenna">
          <path d="M150 114 L150 68" stroke="var(--mascot-outline)" strokeWidth={4} strokeLinecap="round" />
          <circle cx={150} cy={56} r={14} fill="var(--mascot-core)" opacity={0.35} className="pebble-halo" />
          <circle cx={150} cy={56} r={11} fill="var(--mascot-core)" />
          {ARCS.slice(0, arcs).map((d, index) => (
            <path
              key={d}
              d={d}
              fill="none"
              stroke="var(--mascot-signal)"
              strokeWidth={4}
              strokeLinecap="round"
              className="pebble-arc"
              style={{ "--arc": index } as CSSProperties}
            />
          ))}
        </g>

        <rect x={60} y={110} width={180} height={152} rx={72} fill="var(--mascot-body)" />
        <ellipse cx={104} cy={140} rx={24} ry={9} transform="rotate(-30 104 140)" fill="var(--mascot-shine)" opacity={0.2} />
        {[98, 202].map((x) => (
          <ellipse key={x} cx={x} cy={212} rx={11} ry={6} fill="var(--mascot-core)" opacity={0.4} />
        ))}
        <circle cx={150} cy={243} r={9} fill="var(--mascot-core)" className="pebble-core" />

        {/* outer group: follows the pointer; inner group: the look of the current state */}
        <g ref={lookRef} className="pebble-follow">
          <g className="pebble-look">
            <g className="pebble-glance">
              <Eyes state={state} face={face} />
            </g>
          </g>
        </g>
        {state === "conflict" && (
          <>
            <path d="M100 150 L134 142" {...line} />
            <path d="M166 142 L200 150" {...line} />
          </>
        )}
        <Mouth state={state} tier={tier} face={face} />
        {face === "celebrate" && (
          <g fill="var(--mascot-core)">
            {["M54 62", "M250 54", "M268 150"].map((from) => (
              <path key={from} d={`${from} ${SPARKLE}`} className="pebble-sparkle" />
            ))}
          </g>
        )}
        <Badge state={state} />
        {state === "thinking" && (
          <g>
            {[0, 1, 2].map((i) => (
              <circle
                key={i}
                cx={212 + i * 22}
                cy={84 - i * 10}
                r={6 + i}
                fill="var(--mascot-signal)"
                className="pebble-dot"
                style={{ "--dot": i } as CSSProperties}
              />
            ))}
          </g>
        )}
        {state === "saved" && (
          <g>
            <path d="M58 70 L64 88 L82 94 L64 100 L58 118 L52 100 L34 94 L52 88Z" fill="var(--mascot-core)" className="pebble-sparkle" />
          </g>
        )}
        {state === "error" && (
          <g>
            <path d="M102 148 L132 140" {...line} />
            <path d="M168 140 L198 148" {...line} />
          </g>
        )}
      </g>
    </svg>
  );
}
