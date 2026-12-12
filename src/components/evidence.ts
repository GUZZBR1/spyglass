/** Third-party findings, checked against each source on 2026-12-12. None is a Spyglass result. */
export type Evidence = { figure: string; text: string; source: string; url: string; about: string };

const VOXEL = { about: "Voxel51 survey of 709 visual AI professionals", source: "Voxel51, 2026", url: "https://voxel51.com/whitepapers/state-of-physical-ai-2026" };

export const DATA: Evidence[] = [
  { figure: "99%", text: "describe their data annotation process as painful.", ...VOXEL },
  { figure: "73%", text: "spend at least a quarter of their time on data work.", ...VOXEL },
  { figure: "46%", text: "struggle to identify which samples are worth labeling.", ...VOXEL },
  { figure: "36%", text: "say more than half of their annotated data never reaches production.", ...VOXEL },
];

export const CASE: Evidence[] = [
  {
    figure: "10×",
    text: "faster labeling of surgical video reported by Surgical Data Science Collective, with 2.3M frames processed in one month.",
    about: "Reported by Lightly, maker of the tool", source: "Lightly case study",
    url: "https://www.lightly.ai/case-studies/sdsc",
  },
];
