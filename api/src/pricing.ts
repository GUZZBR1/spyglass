/**
 * Single source of truth for Spyglass prices. The server is the financial
 * authority: the CLI displays what the estimate endpoint returns from here,
 * and the docs/landing numbers are guarded against these constants by the
 * docs consistency test. Change a price here and nowhere else.
 *
 * Money is integer microdollars (1 USD = 1,000,000) end to end, so an image
 * at US$0.002 never rounds through cents. Charging is per produced
 * frame/image, displayed to customers as time: video at the 1 FPS reference
 * density is US$6/hour = US$0.10/minute, so one produced video frame is
 * exactly US$6/3600. The deterministic rounding rule is
 * ceil(frames * 5000 / 3) microdollars — 3,600 frames settle at exactly
 * 6,000,000, never 6,001,200.
 */
export const PRICING = {
  currency: "USD",
  unit: "micro_usd",
  video_usd_per_hour_at_1fps: 6,
  video_usd_per_minute_at_1fps: 0.1,
  image_usd_per_1000: 2,
  image_micro: 2_000,
  discover_standalone_micro: 250_000, // US$0.25 flat per standalone execution
  discover_included_max_frames: 20, // included with annotate, up to this many sampled frames
  beta_grant_micro: 20_000_000, // US$20 free balance per invited account
} as const;

/** Exact charge for produced video frames: ceil(frames * 5000 / 3) micro. */
export const videoFramesMicro = (frames: number) => Math.ceil((frames * 5000) / 3);
export const imagesMicro = (images: number) => images * PRICING.image_micro;
export const usd = (micro: number) => micro / 1_000_000;
/** Display form: $20.00, $0.25, $0.012. Never rounded: a quoted cost must
 *  still cover the job when sent back as the maximum. */
export const dollars = (micro: number) =>
  `$${usd(micro).toFixed(6).replace(/(\.\d{2,}?)0+$/, "$1")}`;
