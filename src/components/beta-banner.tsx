/** Early-web "under construction" notice. The GIF is drawn for this site. */
export function BetaBanner() {
  return (
    <aside className="beta" aria-label="Beta notice">
      <picture>
        <source srcSet="/under-construction.png" media="(prefers-reduced-motion: reduce)" />
        <img src="/under-construction.gif" width="468" height="80" alt="Under construction: beta test" />
      </picture>
      <p>spyglass is in beta. You are seeing an early version, so things may change or break.</p>
    </aside>
  );
}
