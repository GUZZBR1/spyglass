// Browser entry for the invite page: draws the shared shore into the page's canvas.
import { drawShore, NIGHT } from "../../src/components/shore-draw";

const canvas = document.getElementById("scene");
if (canvas instanceof HTMLCanvasElement) drawShore(canvas, NIGHT);
