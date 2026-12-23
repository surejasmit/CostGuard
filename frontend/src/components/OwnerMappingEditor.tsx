import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Edit3, Plus, Trash2, Users, X } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { toast } from "sonner";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { OwnerMapping } from "../types/api";
import { ConfirmDialog, EmptyState } from "./UiPrimitives";
import { Button } from "./ui/Button";

export function OwnerMappingEditor({
  accountId,
  mappings,
  canAct,
  prefillRawIdentity,
  onClearPrefill,
  onMappingsChanged,
}: {
  accountId: string;
  mappings: OwnerMapping[];
  canAct: boolean;
  prefillRawIdentity?: string;
  onClearPrefill?: () => void;
  onMappingsChanged?: () => void;
}) {
  const qc = useQueryClient();
  const [rawIdentity, setRawIdentity] = useState(prefillRawIdentity || "");
  const [displayName, setDisplayName] = useState("");
  const [team, setTeam] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDisplay, setEditDisplay] = useState("");
  const [editTeam, setEditTeam] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<OwnerMapping | null>(null);

  const rawIdInputId = useId();
  const displayInputId = useId();
  const teamInputId = useId();

  useEffect(() => {
    if (prefillRawIdentity) {
      setRawIdentity(prefillRawIdentity);
      onClearPrefill?.();
    }
  }, [prefillRawIdentity, onClearPrefill]);

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: queryKeys.ownerMappings(accountId) });
    void qc.invalidateQueries({ queryKey: queryKeys.owners(accountId) });
    void qc.invalidateQueries({ queryKey: queryKeys.attributionSummary(accountId) });
    onMappingsChanged?.();
  };

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<OwnerMapping>(`/accounts/${accountId}/owner-mappings`, {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({
          raw_identity: rawIdentity.trim(),
          display_name: displayName.trim(),
          team: team.trim() || null,
        }),
      }),
    onSuccess: (created) => {
      toast.success(
        `Mapped ${created.raw_identity} → ${created.display_name}. Refresh attribution to re-apply.`,
      );
      setRawIdentity("");
      setDisplayName("");
      setTeam("");
      invalidateAll();
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to save owner mapping");
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, name, teamName }: { id: string; name: string; teamName: string }) =>
      apiRequest<OwnerMapping>(`/accounts/${accountId}/owner-mappings/${id}`, {
        method: "PUT",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({
          display_name: name.trim(),
          team: teamName.trim() || null,
        }),
      }),
    onSuccess: (updated) => {
      toast.success(`Updated mapping for ${updated.raw_identity}`);
      setEditingId(null);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to update mapping");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/accounts/${accountId}/owner-mappings/${id}`, {
        method: "DELETE",
        idempotencyKey: makeIdempotencyKey(),
      }),
    onSuccess: () => {
      toast.success(`Removed alias mapping for ${deleteTarget?.raw_identity ?? "identity"}`);
      setDeleteTarget(null);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to delete mapping");
    },
  });

  return (
    <section aria-label="Owner identity mapping editor" className="cg-card p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] bg-accent text-primary shrink-0">
            <Users className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">Owner Identity Mappings</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Merge IAM usernames, assumed-role sessions, and tag aliases into one person or team.
            </p>
          </div>
        </div>
      </div>

      {canAct && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!rawIdentity.trim() || !displayName.trim()) return;
            createMutation.mutate();
          }}
          className="grid grid-cols-1 md:grid-cols-4 gap-3 rounded-[var(--radius-md)] border border-border bg-muted/40 p-4 items-end"
        >
          <div>
            <label htmlFor={rawIdInputId} className="block text-xs font-medium text-foreground mb-1">
              Raw AWS Identity / Tag Value
            </label>
            <input
              id={rawIdInputId}
              required
              value={rawIdentity}
              onChange={(e) => setRawIdentity(e.target.value)}
              placeholder="e.g. DeployRole/alice or alice-cli"
              className="cg-input w-full min-h-[40px] px-3 py-1.5 rounded-[var(--radius-sm)] text-xs font-mono"
            />
          </div>
          <div>
            <label htmlFor={displayInputId} className="block text-xs font-medium text-foreground mb-1">
              Display Name
            </label>
            <input
              id={displayInputId}
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g. Alice Chen"
              className="cg-input w-full min-h-[40px] px-3 py-1.5 rounded-[var(--radius-sm)] text-xs"
            />
          </div>
          <div>
            <label htmlFor={teamInputId} className="block text-xs font-medium text-foreground mb-1">
              Team (optional)
            </label>
            <input
              id={teamInputId}
              value={team}
              onChange={(e) => setTeam(e.target.value)}
              placeholder="e.g. Platform"
              className="cg-input w-full min-h-[40px] px-3 py-1.5 rounded-[var(--radius-sm)] text-xs"
            />
          </div>
          <div>
            <Button
              type="submit"
              variant="primary"
              loading={createMutation.isPending}
              loadingText="Saving..."
              icon={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}
              className="w-full"
            >
              Add Alias Mapping
            </Button>
          </div>
        </form>
      )}

      {mappings.length === 0 ? (
        <EmptyState
          title="No owner mappings configured"
          description="Raw IAM usernames and tag values appear as-is until you merge aliases here."
        />
      ) : (
        <div tabIndex={0} className="cg-table-wrap border border-border rounded-[var(--radius)]">
          <table className="cg-table cg-table-responsive text-sm">
            <caption>Configured raw identity to owner display name mappings</caption>
            <thead>
              <tr className="text-left text-xs font-medium text-muted-foreground border-b border-border bg-muted">
                <th className="py-2.5 px-3.5">Raw AWS Identity</th>
                <th className="py-2.5 px-3.5">Display Name</th>
                <th className="py-2.5 px-3.5">Team</th>
                {canAct && <th className="py-2.5 px-3.5 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {mappings.map((m) => {
                const isEditing = editingId === m.id;
                return (
                  <tr key={m.id}>
                    <td data-label="Raw Identity" className="py-2.5 px-3.5 font-mono text-xs text-foreground">
                      {m.raw_identity}
                    </td>
                    <td data-label="Display Name" className="py-2.5 px-3.5">
                      {isEditing ? (
                        <input
                          aria-label={`Edit display name for ${m.raw_identity}`}
                          value={editDisplay}
                          onChange={(e) => setEditDisplay(e.target.value)}
                          className="cg-input min-h-[34px] px-2.5 py-1 rounded-[var(--radius-sm)] text-xs w-full"
                        />
                      ) : (
                        <span className="font-medium text-foreground">{m.display_name}</span>
                      )}
                    </td>
                    <td data-label="Team" className="py-2.5 px-3.5 text-xs text-muted-foreground">
                      {isEditing ? (
                        <input
                          aria-label={`Edit team for ${m.raw_identity}`}
                          value={editTeam}
                          onChange={(e) => setEditTeam(e.target.value)}
                          className="cg-input min-h-[34px] px-2.5 py-1 rounded-[var(--radius-sm)] text-xs w-full"
                        />
                      ) : (
                        m.team || "—"
                      )}
                    </td>
                    {canAct && (
                      <td data-label="Actions" className="py-2.5 px-3.5 text-right">
                        <div className="inline-flex items-center gap-1.5 justify-end">
                          {isEditing ? (
                            <>
                              <Button
                                size="sm"
                                variant="primary"
                                aria-label={`Save mapping ${m.raw_identity}`}
                                loading={updateMutation.isPending}
                                onClick={() =>
                                  updateMutation.mutate({
                                    id: m.id,
                                    name: editDisplay,
                                    teamName: editTeam,
                                  })
                                }
                                icon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
                              >
                                Save
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                aria-label="Cancel edit"
                                onClick={() => setEditingId(null)}
                                icon={<X className="h-3.5 w-3.5" aria-hidden="true" />}
                              >
                                Cancel
                              </Button>
                            </>
                          ) : (
                            <>
                              <Button
                                size="sm"
                                variant="ghost"
                                aria-label={`Edit mapping ${m.raw_identity}`}
                                onClick={() => {
                                  setEditingId(m.id);
                                  setEditDisplay(m.display_name);
                                  setEditTeam(m.team || "");
                                }}
                                icon={<Edit3 className="h-3.5 w-3.5" aria-hidden="true" />}
                              >
                                Edit
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                aria-label={`Delete mapping ${m.raw_identity}`}
                                onClick={() => setDeleteTarget(m)}
                                icon={<Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />}
                              />
                            </>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        confirmVariant="danger"
        confirmLabel="Remove Mapping"
        title="Remove owner alias mapping?"
        description={`Future attribution refreshes will display raw identity "${deleteTarget?.raw_identity ?? ""}" instead of "${deleteTarget?.display_name ?? ""}".`}
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
      />
    </section>
  );
}
