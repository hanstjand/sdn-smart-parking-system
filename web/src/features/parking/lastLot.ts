// Remembers which lot this browser looked at last, so "/" reopens it.
// Storage can be unavailable (private mode, blocked site data); then "/" just opens the first lot.
const KEY = "parksmart:lastLot";

export function rememberLot(lotId: string) {
  try {
    localStorage.setItem(KEY, lotId);
  } catch {
    // ignore
  }
}

export function recallLot(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}
