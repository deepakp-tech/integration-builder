/** Two letters, because one letter is shared by several apps. Decorative: the name is always next to it. */
export function AppTile({ name }: { name: string }) {
  const letters = name.trim().slice(0, 2);
  return <span className="tile" aria-hidden="true">{letters.charAt(0).toUpperCase() + letters.slice(1)}</span>;
}
