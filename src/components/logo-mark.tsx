type LogoMarkProps = {
  width: number;
  height: number;
};

/** The spyglass symbol: four squares in an S (tetromino) shape. Paints with currentColor, so it follows the text color of its parent. */
export function LogoMark({ width, height }: LogoMarkProps) {
  return (
    <svg viewBox="0 0 30 20" width={width} height={height} aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M10.5 0h9v9h-9zM21 0h9v9h-9zM0 10.5h9v9H0zM10.5 10.5h9v9h-9z" />
    </svg>
  );
}
