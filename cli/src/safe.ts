/** File names and server text are not ours: printed raw, their control and bidi characters can
 *  clear the screen, rewrite earlier lines or reorder what a person reads (CWE-150). */
const UNSAFE = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069]/g;
const escape = (character: string) => `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`;

/** For whole messages: keeps line breaks and tabs. Valid JSON stays the same JSON. */
export const safe = (text: string) => text.replace(UNSAFE, escape);
/** For a name placed inside a message: it must not start a line of its own either. */
export const oneLine = (name: string) => safe(name).replace(/[\t\n]/g, escape);
