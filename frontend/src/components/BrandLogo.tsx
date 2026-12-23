import { AnimatedLogo } from "@/components/ui/animated-logo";

export function BrandMark({
  size = 36,
  animate = false,
  monochrome = false,
  tone = "light",
  replayToken = 0,
}: {
  size?: number;
  animate?: boolean;
  monochrome?: boolean;
  tone?: "light" | "dark";
  replayToken?: number;
}) {
  return (
    <AnimatedLogo
      size={size}
      animate={animate}
      monochrome={monochrome}
      tone={tone}
      replayToken={replayToken}
    />
  );
}

export function BrandLogo({
  size = 34,
  animate = false,
  tone = "light",
  replayToken = 0,
  subtitle,
}: {
  size?: number;
  animate?: boolean;
  tone?: "light" | "dark";
  replayToken?: number;
  subtitle?: string;
}) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <BrandMark size={size} animate={animate} tone={tone} replayToken={replayToken} />
      <span className="flex flex-col leading-tight">
        <span className="font-bold text-base sm:text-lg tracking-[-0.03em] text-foreground">
          Cost<span className="text-primary">Guard</span>
        </span>
        {subtitle && (
          <span className="text-[11px] font-medium text-muted-foreground">{subtitle}</span>
        )}
      </span>
    </span>
  );
}
