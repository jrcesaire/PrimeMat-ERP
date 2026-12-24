/**
 * Message de résultat d'une action, annoncé aux lecteurs d'écran :
 * une erreur interrompt (`alert`), une réussite attend (`status`).
 */
import { cn } from "@/lib/utils";

export function Notice({
  tone,
  children,
  className,
}: {
  tone: "success" | "danger";
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={cn(
        "rounded-control px-4 py-2 text-body",
        tone === "danger"
          ? "bg-danger-soft text-danger"
          : "bg-success-soft text-success",
        className,
      )}
    >
      {children}
    </div>
  );
}
