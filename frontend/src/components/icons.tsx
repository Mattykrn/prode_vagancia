import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

const STROKE_PROPS = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

export function BallIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.2l3.1 2.25-1.18 3.62h-3.84L8.9 9.45 12 7.2z" />
      <path d="M12 3v4.2M4.2 9.4l4.7.05M7.1 19.4l3.64-6.33M16.9 19.4l-3.64-6.33M19.8 9.4l-4.7.05" />
    </svg>
  );
}

export function TrophyIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M8 4h8v5a4 4 0 0 1-8 0V4z" />
      <path d="M8 6H5.5a2 2 0 0 0 0 4H8M16 6h2.5a2 2 0 0 1 0 4H16" />
      <path d="M12 13v3M9 20h6M10 16h4l.6 4H9.4L10 16z" />
    </svg>
  );
}

export function CalendarIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <rect x="3.5" y="5" width="17" height="15" rx="3" />
      <path d="M8 3.5v3M16 3.5v3M3.5 9.5h17" />
    </svg>
  );
}

export function PencilIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M4 20l.8-4.2L16.2 4.4a1.7 1.7 0 0 1 2.4 0l1 1a1.7 1.7 0 0 1 0 2.4L8.2 19.2 4 20z" />
      <path d="M14.8 5.8l3.4 3.4" />
    </svg>
  );
}

export function LogoutIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4" />
      <path d="M15 16l4-4-4-4M19 12H9" />
    </svg>
  );
}

export function ChevronDownIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M6 9l6 6 6-6" />
    </svg>
  );
}

export function CheckIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M5 12.5l4.2 4.2L19 7" />
    </svg>
  );
}

export function MinusIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M5 12h14" />
    </svg>
  );
}

export function PlusIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

export function AlertIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <path d="M12 4L3.2 19.2h17.6L12 4z" />
      <path d="M12 9.5v4.5M12 16.8h.01" />
    </svg>
  );
}

export function LockIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24" {...STROKE_PROPS} {...props}>
      <rect x="5" y="10.5" width="14" height="9.5" rx="2.2" />
      <path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" />
    </svg>
  );
}
