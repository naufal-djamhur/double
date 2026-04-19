"use client";
import Image from "next/image";
import cocoImg from "@/assets/coco.png";

interface Props {
  size?: "xs" | "sm" | "md" | "lg";
  pulse?: boolean;
  className?: string;
}

const SIZE_MAP = {
  xs: { container: "w-5 h-5", px: 20 },
  sm: { container: "w-7 h-7", px: 28 },
  md: { container: "w-9 h-9", px: 36 },
  lg: { container: "w-12 h-12", px: 48 },
};

export function CocoAvatar({ size = "sm", pulse = false, className = "" }: Props) {
  const s = SIZE_MAP[size];
  return (
    <div
      className={[
        "rounded-full overflow-hidden shrink-0 select-none",
        "ring-2 ring-offset-1 ring-offset-background",
        pulse
          ? "ring-primary/50 shadow-lg shadow-primary/20"
          : "ring-transparent",
        s.container,
        className,
      ].join(" ")}
      aria-label="Coco"
    >
      <Image
        src={cocoImg}
        alt="Coco"
        width={s.px}
        height={s.px}
        className="w-full h-full object-cover"
        priority
      />
    </div>
  );
}
