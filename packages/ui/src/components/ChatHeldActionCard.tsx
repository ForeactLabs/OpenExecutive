"use client";

import { CardDetailValue } from "@/components/CardDetailValue";
import { cardDetails, type CardDetail } from "@/lib/cardDetails";
import { useEffect, useState } from "react";

import TextDraft from "@/components/briefing/TextDraft";
import { oneText, TEXT_TOOL } from "@/lib/textDraft";
import HeldFieldsEdit, { heldFields } from "@/components/HeldFieldsEdit";
import Button, { buttonClass } from "@/components/ui/Button";
import { NO, yesWord } from "@/lib/cardWords";
import {
  approveDecision,
  approveLeadCard,
  getDecision,
  rejectDecision,
  type DecisionInstance,
  type LeadCardField,
} from "@/lib/api";

// The chat: a step the Executive held for your OK (orchestrator/levels.py,
// or a teammate's step their department held), shown under its reply.
// Its yes button (the step's own verb, else Do it) carries out exactly the
// call shown, on the server; Skip drops it. The same card is on Today and in your chat app. Under a reply in the
// chat (``onApprove``), Approve goes through the chat itself: the server
// approves it as this button does and the Executive carries on with what
// you asked (decisions.approve_in_chat).

import { parseOffers, useNextTimeRule } from "@/components/briefing/NextTimeRule";

// What the chat shows you said when you tapped Approve on a card there.
export const APPROVED_MESSAGE = "Approved";

interface HeldPayload {
  // The server's word that this is the card for one held step, whichever
  // check held it (Approvals, Your rules, Careful, In training):
  // decisions.get_decision's ``held_step``. Never told from its kind here.
  heldStep: boolean;
  // In training: what approving lets it do on its own from now on.
  allowLabel: string | null;
  summary: string;
  reason: string;
  details: CardDetail[];
  fields: LeadCardField[];
  offers: unknown;
  yes: string;
  // Its choices spelled out: what yes does, and what no means.
  yesLine: string;
  noLine: string;
  // The step it holds: a text shows as a draft (TextDraft).
  tool: string;
}

function readPayload(instance: DecisionInstance): HeldPayload | null {
  try {
    const raw = JSON.parse(instance.proposed_payload_json || "{}");
    if (typeof raw.summary !== "string") return null;
    const details = Array.isArray(raw.details) ? raw.details : [];
    return {
      heldStep: raw.held_step === true,
      // Only for a reader whose Approve the server learns from
      // (decisions.get_decision's ``may_allow``).
      allowLabel:
        raw.may_allow === true && typeof raw.allow?.label === "string" && raw.allow.label ? raw.allow.label : null,
      summary: raw.summary,
      reason: typeof raw.reason === "string" ? raw.reason : "",
      details: cardDetails(details),
      fields: heldFields(raw.fields),
      offers: raw.offers,
      yes: yesWord(raw.yes),
      yesLine: typeof raw.yes_line === "string" && raw.yes_line ? raw.yes_line : yesWord(raw.yes),
      noLine: typeof raw.no_line === "string" && raw.no_line ? raw.no_line : NO,
      tool: typeof raw.tool === "string" ? raw.tool : "",
    };
  } catch {
    return null;
  }
}

const DONE = new Set(["approved_unchanged", "approved_with_edit", "executed"]);

export default function ChatHeldActionCard({
  id,
  onApprove,
  approveDisabled = false,
  lockApprove = false,
}: {
  id: number;
  // Resolves once the chat's turn has ended (or nothing was sent).
  onApprove?: (id: number, input?: Record<string, string>, allow?: boolean) => Promise<void> | void;
  approveDisabled?: boolean;
  // The turn that held this step is still running: no Approve yet, with or
  // without a chat handler (``approveDisabled`` only stops one through the chat).
  lockApprove?: boolean;
}) {
  const [instance, setInstance] = useState<DecisionInstance | null>(null);
  // Approve went to the chat, which carries on from it.
  const [handed, setHanded] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shownPayload = instance ? readPayload(instance) : null;
  // The card stays in the chat once done, so nothing to drop.
  const nextTime = useNextTimeRule(parseOffers(shownPayload?.offers), () => {}, editing);

  useEffect(() => {
    const controller = new AbortController();
    getDecision(id, controller.signal)
      .then(setInstance)
      .catch(() => { /* not this person's to see, or gone: the chip stays */ });
    return () => controller.abort();
  }, [id]);

  if (!instance) return null;
  const payload = readPayload(instance);
  if (!payload || !payload.heldStep) return null;
  const done = DONE.has(instance.status) || handed;
  // One text reads like a draft; a card of several stays a list.
  const isText = payload.tool === TEXT_TOOL && oneText(payload.details);
  // Approve through the chat: "Approved" while its turn runs, then the
  // card as the server has it now (done, or still waiting when it was
  // refused or nothing was sent), so it never stays "Approved" on a guess.
  // `chosen`: the Next time rule picked as one of the card's choices.
  const viaChat = async (input?: Record<string, string>, chosen?: number) => {
    if (!onApprove || approveDisabled || lockApprove) return;
    setHanded(true);
    setEditing(false);
    let now: DecisionInstance | null = null;
    try {
      await nextTime.withRule(
        async () => {
          try {
            // `allow` only when this card says its Approve teaches the kind.
            await onApprove(instance.id, input, payload.allowLabel ? true : undefined);
          } finally {
            try {
              now = await getDecision(instance.id);
              setInstance(now);
            } catch {
              /* gone or not this person's: what the reply says stands */
            }
          }
        },
        () => now !== null && DONE.has(now.status),
        chosen,
      );
    } finally {
      setHanded(false);
    }
  };
  const waiting = instance.status === "proposed";
  if (!done && !waiting) return null;

  const act = async (label: string, call: () => Promise<DecisionInstance>, approving = true, chosen?: number) => {
    setBusy(label);
    setError(null);
    try {
      if (approving) await nextTime.withRule(async () => setInstance(await call()), undefined, chosen);
      else setInstance(await call());
    } catch (err) {
      setError(err instanceof Error ? err.message : "That didn't go through.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <article className="mt-3 rounded-2xl border border-line bg-surface-elevated p-4 sm:p-5">
      <div className="text-xs font-semibold uppercase tracking-wide text-accent">Waiting for your OK</div>
      <div className="mt-1 text-base sm:text-[17px] font-semibold leading-snug text-fg break-words whitespace-pre-line">
        {payload.summary}
      </div>
      {payload.reason && !done && (
        <p className="mt-1.5 text-sm text-fg-muted">I waited because {payload.reason}.</p>
      )}
      {editing && !done ? (
        <HeldFieldsEdit
          id={instance.id}
          fields={payload.fields}
          yes={payload.yes}
          busy={busy !== null || lockApprove || (onApprove !== undefined && approveDisabled)}
          onCancel={() => setEditing(false)}
          onApprove={(changed) => {
            const input = Object.keys(changed).length > 0 ? changed : undefined;
            if (onApprove) {
              void viaChat(input);
              return;
            }
            void act("Doing it…", () =>
              input || payload.allowLabel
                ? approveLeadCard(instance.id, { ...(input ? { input } : {}), ...(payload.allowLabel ? { allow: true } : {}) })
                : approveDecision(instance.id),
            );
          }}
        />
      ) : (
      <>
      {isText && !done && (
        <TextDraft
          details={payload.details}
          canEdit={payload.fields.length > 0}
          disabled={busy !== null || lockApprove}
          onEdit={() => setEditing(true)}
        />
      )}
      {!isText && payload.details.length > 0 && !done && (
        <dl className="mt-3 flex flex-col gap-2 rounded-xl border border-line bg-surface p-3">
          {payload.details.map((d) => (
            <div key={d.field} className="min-w-0">
              <dt className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{d.field}</dt>
              <dd className="whitespace-pre-wrap break-words text-[15px] leading-snug text-fg"><CardDetailValue detail={d} /></dd>
            </div>
          ))}
        </dl>
      )}
      {!done && payload.allowLabel && (
        // In training asks once: Approve is the OK for this kind of step.
        <p className="mt-3 text-sm leading-snug text-fg-muted">{`Approving lets me do this on my own from now on: ${payload.allowLabel}.`}</p>
      )}
      {done ? (
        <p className="mt-3 text-sm font-semibold text-emerald-700 dark:text-emerald-300">{DONE.has(instance.status) ? "✓ Done." : "✓ Approved."}</p>
      ) : (
        // One choice a row, each saying what it does, the no-choice last.
        <div className="mt-4 flex flex-col gap-2" role="group" aria-label="Choices">
          {[
            { label: payload.yesLine, detail: "", chosen: undefined as number | undefined },
            ...nextTime.choices.map(({ i, line }) => ({
              label: `${payload.yesLine}, and don't ask me next time`,
              detail: `${line} goes on its own. You can remove it in Your rules.`,
              chosen: i as number | undefined,
            })),
          ].map((c, n) => (
            <button
              key={c.label}
              type="button"
              onClick={() => {
                if (onApprove) {
                  void viaChat(undefined, c.chosen);
                  return;
                }
                void act(
                  "Doing it…",
                  () => (payload.allowLabel ? approveLeadCard(instance.id, { allow: true }) : approveDecision(instance.id)),
                  true,
                  c.chosen,
                );
              }}
              disabled={busy !== null || lockApprove || (onApprove !== undefined && approveDisabled)}
              className={buttonClass(
                n === 0 ? "primary" : "secondary",
                "md",
                "h-auto min-h-11 w-full flex-col items-start whitespace-normal py-2 text-left",
              )}
            >
              <span>{n === 0 && busy ? busy : c.label}</span>
              {c.detail && <span className="mt-0.5 text-sm font-normal opacity-80">{c.detail}</span>}
            </button>
          ))}
          {payload.fields.length > 0 && !isText && (
            <Button
              variant="secondary"
              className="h-auto min-h-11 w-full justify-start whitespace-normal py-2 text-left"
              onClick={() => setEditing(true)} disabled={busy !== null || lockApprove}
            >
              Change the words first
            </Button>
          )}
          <Button
            variant="ghost"
            className="h-auto min-h-11 w-full justify-start whitespace-normal border border-line py-2 text-left"
            onClick={() => void act("Skipping…", () => rejectDecision(instance.id), false)}
            disabled={busy !== null}
          >
            {payload.noLine}
          </Button>
        </div>
      )}
      </>
      )}
      {nextTime.done}
      {error && <p className="mt-2 text-sm text-red-500">{error}</p>}
    </article>
  );
}
