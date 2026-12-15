export declare function isAmbiguous(concept: {
  name?: string;
  categories?: Record<string, number>;
}): boolean;

export declare function verifyConcepts(
  ai: { run: (model: string, input: unknown) => Promise<unknown> } | undefined,
  report: { concepts?: Array<Record<string, unknown>> },
  readFrame: (index: number) => Promise<Uint8Array | null>,
  onFailure?: () => void,
  stats?: { calls: number; ambiguous: number },
): Promise<{ concepts?: Array<Record<string, unknown>> }>;
