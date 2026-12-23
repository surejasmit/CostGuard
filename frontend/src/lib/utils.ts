export type ClassValue = string | number | boolean | null | undefined;

export function cn(...inputs: ClassValue[]): string {
  const classes: string[] = [];
  for (const input of inputs) {
    if (typeof input === "string" && input.trim().length > 0) {
      classes.push(input.trim());
    } else if (typeof input === "number") {
      classes.push(String(input));
    }
  }
  return classes.join(" ");
}
