import { Check, Copy, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";

// ── Button ──
type ButtonVariant = "primary" | "secondary" | "danger" | "text";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
  size?: "sm" | "md";
}

const VARIANT_CLS: Record<ButtonVariant, string> = {
  primary: "bg-navy text-white hover:bg-navy-soft border border-navy",
  secondary: "bg-surface text-ink border border-rule-strong hover:bg-surface-hover",
  danger: "bg-bad text-white border border-bad hover:opacity-90",
  text: "bg-transparent text-navy border border-transparent hover:underline underline-offset-4 px-2",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className = "",
  children,
  type = "button",
  ...rest
}: ButtonProps) {
  const heightCls = size === "sm" ? "h-8 px-3 text-[12px]" : "h-9 px-3.5 text-[13px]";
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={[
        "inline-flex items-center justify-center gap-2 font-medium rounded transition-colors disabled:opacity-55 disabled:cursor-not-allowed whitespace-nowrap",
        heightCls,
        VARIANT_CLS[variant],
        className,
      ].join(" ")}
      {...rest}
    >
      {loading ? "Working…" : children}
    </button>
  );
}

// ── StatusBadge ──
const BADGE_STYLES: Record<string, string> = {
  active: "bg-[#eaf2ed] text-ok border-ok/30",
  accepted: "bg-[#eaf2ed] text-ok border-ok/30",
  verified: "bg-[#eaf2ed] text-ok border-ok/30",
  pending: "bg-[#faf4e4] text-[#6d5110] border-gold/40",
  invite_pending: "bg-[#faf4e4] text-[#6d5110] border-gold/40",
  draft: "bg-[#eef3f8] text-info border-info/30",
  expired: "bg-[#f7ecec] text-bad border-bad/30",
  invite_expired: "bg-[#f7ecec] text-bad border-bad/30",
  revoked: "bg-[#f7ecec] text-bad border-bad/30",
  invite_revoked: "bg-[#f7ecec] text-bad border-bad/30",
  inactive: "bg-paper text-ink-faint border-rule",
  not_invited: "bg-paper text-ink-faint border-rule",
};

const BADGE_LABELS: Record<string, string> = {
  active: "Active",
  accepted: "Accepted",
  verified: "Verified",
  pending: "Pending",
  invite_pending: "Invite Pending",
  draft: "Draft",
  expired: "Expired",
  invite_expired: "Invite Expired",
  revoked: "Revoked",
  invite_revoked: "Revoked",
  inactive: "Inactive",
  not_invited: "Not Invited",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const cls = BADGE_STYLES[status] ?? "bg-paper text-ink-soft border-rule";
  const text = label ?? BADGE_LABELS[status] ?? status;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium border rounded-sm whitespace-nowrap ${cls}`}
    >
      {text}
    </span>
  );
}

// ── PageHeader ──
export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4 pb-5 border-b border-rule">
      <div className="min-w-0">
        <h1 className="text-[28px] font-semibold text-navy">{title}</h1>
        {description && <p className="text-ink-soft mt-1 max-w-[72ch]">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
}

// ── EmptyState ──
export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="bg-surface border border-rule rounded p-8 text-center">
      <div className="font-serif text-[18px] font-semibold text-navy">{title}</div>
      <p className="text-[13px] text-ink-soft mt-1 max-w-md mx-auto">{description}</p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

// ── Modal ──
export function Modal({
  open,
  title,
  onClose,
  children,
  maxWidth = "max-w-lg",
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  maxWidth?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy/45 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className={`w-full ${maxWidth} bg-surface border border-rule-strong rounded`}>
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-rule">
          <h2 className="font-serif text-[18px] font-semibold text-navy">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="p-1 text-ink-faint hover:text-ink rounded"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

// ── Drawer ──
export function Drawer({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-navy/35"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-xl bg-surface border-l border-rule-strong h-full flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-rule">
          <h2 className="font-serif text-[18px] font-semibold text-navy">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="p-1 text-ink-faint hover:text-ink rounded"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}

// ── Toast ──
interface ToastMessage {
  id: number;
  kind: "success" | "error";
  text: string;
}

interface ToastContextValue {
  pushToast: (text: string, kind?: "success" | "error") => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const pushToast = useCallback((text: string, kind: "success" | "error" = "success") => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, kind, text }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3800);
  }, []);

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={[
              "px-4 py-2.5 text-[13px] border rounded bg-surface flex items-center justify-between gap-3",
              t.kind === "error"
                ? "border-bad/50 text-bad bg-[#fdf4f4]"
                : "border-ok/40 text-ok bg-[#f3f8f5]",
            ].join(" ")}
          >
            <span>{t.text}</span>
            <button
              type="button"
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              aria-label="Dismiss"
              className="opacity-70 hover:opacity-100"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return ctx;
}

// ── InviteLinkBox ──
export function InviteLinkBox({
  link,
  email,
  expiresAt,
  emailNote,
}: {
  link: string;
  email: string;
  expiresAt: string;
  emailNote?: string | null;
}) {
  const [copied, setCopied] = useState(false);
  const { pushToast } = useToast();

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      pushToast("Invite link copied to clipboard.");
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      pushToast("Could not copy automatically. Select and copy the link.", "error");
    }
  };

  return (
    <div className="bg-paper border border-rule-strong rounded p-4 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="label-caps">Shareable invite link for {email}</span>
        <StatusBadge status="pending" />
      </div>
      <div className="flex items-center gap-2">
        <input
          type="text"
          readOnly
          value={link}
          aria-label="Invite link"
          onFocus={(e) => e.currentTarget.select()}
          className="flex-1 h-9 px-2.5 font-mono text-[12px] bg-surface border border-rule rounded text-ink"
        />
        <Button size="sm" onClick={() => void handleCopy()}>
          {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
          {copied ? "Copied" : "Copy link"}
        </Button>
      </div>
      <div className="text-[11px] text-ink-soft flex flex-wrap items-center justify-between gap-2">
        <span>Expires {formatDate(expiresAt)}</span>
        {emailNote && <span>{emailNote}</span>}
      </div>
    </div>
  );
}

// ── Form field styling helpers ──
export const INPUT_CLS =
  "w-full h-9 px-3 text-[13px] bg-surface border border-rule-strong rounded text-ink placeholder:text-ink-faint focus:border-navy";
export const TEXTAREA_CLS =
  "w-full px-3 py-2 text-[13px] bg-surface border border-rule-strong rounded text-ink placeholder:text-ink-faint focus:border-navy";

export function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <span className="label-caps block">{label}</span>
      {children}
      {hint && !error && <span className="block text-[11px] text-ink-faint">{hint}</span>}
      {error && <span className="block text-[11px] text-bad">{error}</span>}
    </label>
  );
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

