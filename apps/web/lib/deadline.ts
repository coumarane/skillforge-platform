/** Remaining seconds from the two server timestamps, interpolated locally between polls. */
export function remainingSeconds(
  serverNow: string,
  serverDeadlineAt: string,
  receivedAt: number,
  now = Date.now(),
): number {
  const start = Date.parse(serverNow);
  const deadline = Date.parse(serverDeadlineAt);
  if (Number.isNaN(start) || Number.isNaN(deadline)) return 0;
  const elapsed = Math.max(0, now - receivedAt) / 1000;
  return Math.max(0, Math.round((deadline - start) / 1000 - elapsed));
}

export function formatRemaining(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
}

/** If local interpolation and a fresh server reading disagree by more than two seconds, the server wins. */
export function serverWins(localRemaining: number, serverRemaining: number): boolean {
  return Math.abs(localRemaining - serverRemaining) > 2;
}
