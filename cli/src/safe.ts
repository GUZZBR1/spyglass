/** File names and server text are not ours: printed raw, their control and bidi characters can
 *  clear the screen, rewrite earlier lines or reorder what a person reads (CWE-150). */
const UNSAFE = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069]/g;
const escape = (character: string) => `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`;

/** Each argument is one display line. Only the CLI supplies line breaks. */
export const terminalLines = (lines: string[]) => lines.map((line) => line.replace(UNSAFE, escape)).join("\n") + "\n";

/** JSON permits some terminal controls literally. Encode them as JSON escapes. */
export const jsonLine = (value: unknown) => JSON.stringify(value).replace(UNSAFE, escape) + "\n";
