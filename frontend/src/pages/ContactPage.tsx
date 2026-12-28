import { useState } from "react";
import { MarketingShell } from "@/components/MarketingChrome";
import { Button } from "@/components/ui/Button";

export function ContactPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [topic, setTopic] = useState("Self-hosted deployment");
  const [message, setMessage] = useState("");
  const [submitted, setSubmitted] = useState(false);

  return (
    <MarketingShell>
      <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 py-16 md:py-24 grid grid-cols-1 md:grid-cols-12 gap-10">
        <div className="md:col-span-5 space-y-5">
          <div>
            <p className="cg-eyebrow">Contact &amp; About</p>
            <h1 className="cg-display-title mt-2 text-foreground">
              Talk to engineering
            </h1>
            <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
              Questions about Cloudora by SaveYourCred, CloudFormation IAM permissions, self-hosted Docker/Kubernetes deployment, or multi-account AWS Organization rollouts.
            </p>
          </div>

          <div className="rounded-[var(--radius)] border border-border bg-card p-5 space-y-3 text-xs">
            <div>
              <div className="font-semibold text-foreground">About Cloudora by SaveYourCred</div>
              <p className="text-muted-foreground mt-1 leading-relaxed">
                Cloudora (saveyourcred.com) helps teams uncover unused AWS infrastructure across active regions without storing static IAM credentials.
              </p>
            </div>
            <div className="pt-2 border-t border-border">
              <div className="text-muted-foreground">General &amp; Support</div>
              <div className="font-mono font-semibold text-foreground mt-0.5">support@saveyourcred.com</div>
            </div>
            <div>
              <div className="text-muted-foreground">Security Disclosures</div>
              <div className="font-mono font-semibold text-primary mt-0.5">security@saveyourcred.com</div>
            </div>
            <p className="text-muted-foreground pt-2 border-t border-border">
              Security reports receive an acknowledgment within one business day. Do not include live AWS secret keys or customer account IDs in support tickets.
            </p>
          </div>
        </div>

        <div className="md:col-span-7">
          <div className="rounded-[var(--radius)] border border-border bg-card p-6 sm:p-7">
            {submitted ? (
              <div className="space-y-3 text-sm">
                <h2 className="text-lg font-bold text-primary">Message recorded (local preview)</h2>
                <p className="text-muted-foreground">
                  Thanks, {name}. In this local environment, messages are not transmitted to an external mail server. For live assistance, email <span className="font-mono text-foreground">support@saveyourcred.com</span>.
                </p>
                <Button variant="secondary" size="sm" onClick={() => setSubmitted(false)}>
                  Send another note
                </Button>
              </div>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setSubmitted(true);
                }}
                className="space-y-4 text-xs"
              >
                <div>
                  <label htmlFor="contact-name" className="block font-medium text-foreground mb-1.5">
                    Your name
                  </label>
                  <input
                    id="contact-name"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Priya Nair"
                    className="cg-input w-full min-h-[40px] px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="contact-email" className="block font-medium text-foreground mb-1.5">
                    Work email
                  </label>
                  <input
                    id="contact-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="priya@company.com"
                    className="cg-input w-full min-h-[40px] px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="contact-topic" className="block font-medium text-foreground mb-1.5">
                    Topic
                  </label>
                  <select
                    id="contact-topic"
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    className="cg-input w-full min-h-[40px] px-3 py-2 text-sm"
                  >
                    <option>Self-hosted deployment</option>
                    <option>IAM permissions &amp; security review</option>
                    <option>Multi-account onboarding</option>
                    <option>Billing or refund request</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="contact-msg" className="block font-medium text-foreground mb-1.5">
                    Details
                  </label>
                  <textarea
                    id="contact-msg"
                    required
                    rows={4}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="Share your AWS region count, deployment target, or question..."
                    className="cg-input w-full px-3 py-2 text-sm"
                  />
                </div>
                <Button type="submit" variant="primary">
                  Send message
                </Button>
              </form>
            )}
          </div>
        </div>
      </div>
    </MarketingShell>
  );
}
