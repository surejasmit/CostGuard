import {
  AlertTriangle,
  Check,
  ChevronDown,
  Copy,
  ExternalLink,
  HelpCircle,
  Mail,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import {
  AWS_CFN_TROUBLESHOOTING_DOCS_URL,
  CFN_DEFAULTS,
  FIND_REAL_ERROR_STEPS,
  SUPPORT_EMAIL,
  TROUBLESHOOTING_CATEGORIES,
  TROUBLESHOOTING_ITEMS,
  formatTroubleshootingHelpText,
  type TroubleshootingItem,
  type TroubleshootingOwner,
} from "../content/cfnTroubleshooting";
import { SlideOverDrawer } from "./SlideOverDrawer";
import { StatusPill } from "./UiPrimitives";

function ownerTone(owner: TroubleshootingOwner): "sky" | "amber" | "rose" | "neutral" {
  switch (owner) {
    case "User":
      return "sky";
    case "AWS admin":
      return "amber";
    case "CostGuard support":
      return "rose";
    default:
      return "neutral";
  }
}

export function CfnTroubleshootingDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const trimmedQuery = query.trim().toLowerCase();

  const filteredItems = useMemo(() => {
    if (!trimmedQuery) return TROUBLESHOOTING_ITEMS;
    return TROUBLESHOOTING_ITEMS.filter((item) => {
      const haystack = [
        item.title,
        item.exactError,
        item.meaning,
        item.likelyCause,
        item.owner,
        ...item.steps,
        ...(item.keywords ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(trimmedQuery);
    });
  }, [trimmedQuery]);

  const groupedCategories = useMemo(() => {
    return TROUBLESHOOTING_CATEGORIES.map((category) => ({
      category,
      items: filteredItems.filter((item) => item.category === category.id),
    })).filter((group) => group.items.length > 0);
  }, [filteredItems]);

  const toggleItem = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleCopyHelp = async (item: TroubleshootingItem) => {
    const text = formatTroubleshootingHelpText(item);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(item.id);
      toast.success(`Copied fix steps for "${item.title}"`);
      window.setTimeout(() => {
        setCopiedId((cur) => (cur === item.id ? null : cur));
      }, 1800);
    } catch {
      toast.error("Could not copy troubleshooting text");
    }
  };

  return (
    <SlideOverDrawer
      open={open}
      onClose={onClose}
      title="CloudFormation troubleshooting"
      subtitle={`Stack ${CFN_DEFAULTS.stackName} (${CFN_DEFAULTS.region}) · IAM onboarding help`}
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <a
            href={AWS_CFN_TROUBLESHOOTING_DOCS_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[44px] items-center gap-1.5 font-medium text-primary hover:underline"
          >
            AWS CloudFormation troubleshooting docs
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
          <div className="flex flex-wrap items-center gap-3">
            <a
              href={`mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
                `CloudFormation troubleshooting (${CFN_DEFAULTS.stackName})`,
              )}`}
              className="inline-flex min-h-[44px] items-center gap-1.5 text-muted-foreground hover:text-foreground"
            >
              <Mail className="h-3.5 w-3.5" aria-hidden="true" />
              {SUPPORT_EMAIL}
            </a>
            <button
              type="button"
              onClick={onClose}
              className="cg-btn-secondary min-h-[44px] px-4 py-2 text-xs font-medium cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>
      }
    >
      <div className="space-y-6">
        {/* Search box */}
        <div className="space-y-2">
          <label htmlFor="cfn-help-search" className="sr-only">
            Search CloudFormation errors and stack statuses
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="cfn-help-search"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search exact error, status (ROLLBACK_COMPLETE), or role name..."
              className="cg-input min-h-[44px] w-full pl-9 pr-10 py-2 text-sm"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear troubleshooting search"
                className="absolute right-1.5 top-1/2 -translate-y-1/2 inline-flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>
          {trimmedQuery && (
            <p className="text-xs text-muted-foreground">
              Showing {filteredItems.length} matching{" "}
              {filteredItems.length === 1 ? "issue" : "issues"}.
            </p>
          )}
        </div>

        {/* First section: Find the real error */}
        <section
          aria-labelledby="cfn-find-real-error"
          className="rounded-[var(--radius-md)] border border-primary/35 bg-accent/35 p-4 space-y-2.5"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <div>
              <h3 id="cfn-find-real-error" className="text-sm font-semibold text-foreground">
                Find the real error
              </h3>
              <p className="mt-0.5 text-xs text-muted-foreground leading-relaxed">
                CloudFormation console &gt; select stack{" "}
                <code className="font-mono text-foreground">{CFN_DEFAULTS.stackName}</code> &gt;{" "}
                <strong>Events</strong> tab &gt; find the <strong>EARLIEST</strong> failed event
                &gt; read <strong>&quot;Status reason&quot;</strong>. Later failures are usually
                side effects of that first error.
              </p>
            </div>
          </div>
          <ol className="list-decimal pl-5 space-y-1 text-xs text-foreground/90">
            {FIND_REAL_ERROR_STEPS.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </section>

        {/* Grouped collapsible issues */}
        {groupedCategories.length === 0 ? (
          <div className="rounded-[var(--radius-md)] border border-dashed border-input bg-background p-5 text-center space-y-2">
            <p className="text-sm font-medium text-foreground">No matching CloudFormation error</p>
            <p className="text-xs text-muted-foreground">
              Try searching by stack status (e.g.{" "}
              <code className="font-mono text-foreground">ROLLBACK_COMPLETE</code>), role name (
              <code className="font-mono text-foreground">{CFN_DEFAULTS.scanRoleName}</code>), or
              use &quot;My error is not listed&quot; below.
            </p>
            <button
              type="button"
              onClick={() => setQuery("")}
              className="cg-btn-secondary min-h-[44px] px-4 py-2 text-xs font-medium cursor-pointer"
            >
              Reset search
            </button>
          </div>
        ) : (
          <div className="space-y-6">
            {groupedCategories.map(({ category, items }) => (
              <section key={category.id} aria-labelledby={`cfn-cat-${category.id}`} className="space-y-2.5">
                <div>
                  <h3
                    id={`cfn-cat-${category.id}`}
                    className="text-xs font-semibold uppercase tracking-wider text-muted-foreground"
                  >
                    {category.title} ({items.length})
                  </h3>
                  <p className="mt-0.5 text-xs text-muted-foreground">{category.description}</p>
                </div>

                <div className="space-y-2">
                  {items.map((item) => {
                    const isOpen = trimmedQuery.length > 0 || Boolean(expandedIds[item.id]);
                    const panelId = `cfn-item-panel-${item.id}`;
                    const copied = copiedId === item.id;
                    return (
                      <div
                        key={item.id}
                        className="rounded-[var(--radius-md)] border border-border bg-background"
                      >
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          aria-controls={panelId}
                          onClick={() => toggleItem(item.id)}
                          className="flex min-h-[44px] w-full items-start justify-between gap-3 px-3.5 py-3 text-left transition-colors hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-[var(--radius-md)] cursor-pointer"
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="text-sm font-semibold text-foreground leading-snug">
                              {item.title}
                            </div>
                            <code className="block truncate font-mono text-[11px] text-muted-foreground">
                              {item.exactError}
                            </code>
                          </div>
                          <div className="flex shrink-0 items-center gap-2 pt-0.5">
                            <StatusPill label={item.owner} tone={ownerTone(item.owner)} />
                            <ChevronDown
                              className={`h-4 w-4 text-muted-foreground transition-transform duration-150 ${
                                isOpen ? "rotate-180" : ""
                              }`}
                              aria-hidden="true"
                            />
                          </div>
                        </button>

                        {isOpen && (
                          <div
                            id={panelId}
                            className="border-t border-border px-3.5 py-3.5 space-y-3 text-xs"
                          >
                            <div className="rounded-[var(--radius-sm)] border border-border bg-card px-2.5 py-2">
                              <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-1">
                                Exact error
                              </div>
                              <code className="block font-mono text-[11px] text-foreground break-words">
                                {item.exactError}
                              </code>
                            </div>

                            <div className="grid gap-2.5 sm:grid-cols-2">
                              <div>
                                <div className="font-semibold text-foreground">What it means</div>
                                <p className="mt-0.5 text-muted-foreground leading-relaxed">
                                  {item.meaning}
                                </p>
                              </div>
                              <div>
                                <div className="font-semibold text-foreground">Likely cause</div>
                                <p className="mt-0.5 text-muted-foreground leading-relaxed">
                                  {item.likelyCause}
                                </p>
                              </div>
                            </div>

                            <div>
                              <div className="font-semibold text-foreground">How to fix it</div>
                              <ol className="mt-1 list-decimal pl-5 space-y-1 text-foreground/90 leading-relaxed">
                                {item.steps.map((step) => (
                                  <li key={step}>{step}</li>
                                ))}
                              </ol>
                            </div>

                            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-border/70">
                              <span className="text-[11px] text-muted-foreground">
                                Fixed by: <strong className="text-foreground">{item.owner}</strong>
                              </span>
                              <button
                                type="button"
                                onClick={() => void handleCopyHelp(item)}
                                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-input bg-card px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted transition-colors cursor-pointer"
                              >
                                {copied ? (
                                  <>
                                    <Check className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                                    Copied
                                  </>
                                ) : (
                                  <>
                                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                                    Copy error help
                                  </>
                                )}
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}

        {/* My error is not listed */}
        <section
          aria-labelledby="cfn-not-listed"
          className="rounded-[var(--radius-md)] border border-border bg-background p-4 space-y-2.5 text-xs"
        >
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-destructive" aria-hidden="true" />
            <div className="space-y-1.5">
              <h3 id="cfn-not-listed" className="text-sm font-semibold text-foreground">
                My error is not listed
              </h3>
              <p className="text-muted-foreground leading-relaxed">
                Send us the stack&apos;s current <strong>Status</strong> (for example{" "}
                <code className="font-mono text-foreground">ROLLBACK_COMPLETE</code>) and the{" "}
                <strong>earliest failed event Status reason</strong> from the CloudFormation{" "}
                <strong>Events</strong> tab.
              </p>
              <p className="rounded-[var(--radius-sm)] border border-destructive/35 bg-destructive/10 px-3 py-2 text-foreground font-medium leading-relaxed">
                Security warning: Never share AWS access keys (
                <code className="font-mono">AWS_ACCESS_KEY_ID</code>), secret access keys (
                <code className="font-mono">AWS_SECRET_ACCESS_KEY</code>), or temporary session
                tokens in emails or support tickets.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <a
                  href={`mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
                    `CloudFormation help needed (${CFN_DEFAULTS.stackName})`,
                  )}&body=${encodeURIComponent(
                    `Stack name: ${CFN_DEFAULTS.stackName}\nRegion: ${CFN_DEFAULTS.region}\nStack status:\nEarliest failed Status reason:\n\n(Note: Do NOT include AWS access keys or secret keys.)`,
                  )}`}
                  className="inline-flex min-h-[36px] items-center gap-1.5 font-medium text-primary hover:underline"
                >
                  <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                  Email {SUPPORT_EMAIL}
                </a>
                <Link
                  to="/contact"
                  onClick={onClose}
                  className="inline-flex min-h-[36px] items-center gap-1.5 font-medium text-foreground hover:text-primary hover:underline"
                >
                  Open support form
                </Link>
              </div>
            </div>
          </div>
        </section>
      </div>
    </SlideOverDrawer>
  );
}

export function CfnTroubleButton({
  className = "",
  variant = "ghost",
}: {
  className?: string;
  variant?: "ghost" | "secondary";
}) {
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`${
          variant === "secondary"
            ? "cg-btn-secondary min-h-[44px] px-3.5 py-2"
            : "inline-flex min-h-[44px] items-center gap-1.5 rounded-full px-3 py-1.5 text-primary hover:bg-accent/60 hover:underline"
        } inline-flex items-center gap-1.5 text-xs font-semibold transition-colors cursor-pointer ${className}`}
      >
        <HelpCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
        Having trouble?
      </button>
      <CfnTroubleshootingDrawer open={open} onClose={() => setOpen(false)} />
    </>
  );
}
