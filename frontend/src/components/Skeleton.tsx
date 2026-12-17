/** Shapes that match the real content, so nothing jumps when it arrives. */
export function Skeleton({ className = 'h-3.5 w-40' }: { className?: string }) {
  return <span className={`skel ${className}`} aria-hidden="true" />;
}

export function SkeletonRows({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-3.5">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-3">
          <Skeleton className="h-9 w-9 !rounded-md" />
          <Skeleton className="h-3.5 w-40" />
          <Skeleton className="ml-auto h-6 w-24 !rounded-full" />
        </div>
      ))}
    </div>
  );
}
