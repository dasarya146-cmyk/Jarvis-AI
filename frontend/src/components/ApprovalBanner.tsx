import { ShieldAlert, Check, X } from "lucide-react";
import type { PendingApproval } from "../types";

interface Props {
  approvals: PendingApproval[];
  onDecision: (approvalId: string, approved: boolean) => void;
}

export function ApprovalBanner({ approvals, onDecision }: Props) {
  if (approvals.length === 0) return null;

  return (
    <div className="approval-stack">
      {approvals.map((apr) => (
        <div key={apr.approval_id} className="approval-card">
          <div className="approval-head">
            <div className="approval-title">
              <ShieldAlert size={18} />
              <span>Approval Required: {apr.tool_name}</span>
            </div>
            <span className="badge sensitive">{apr.risk_level}</span>
          </div>
          <div className="muted">{apr.description}</div>
          <pre className="approval-args">
            {JSON.stringify(apr.arguments, null, 2)}
          </pre>
          <div className="approval-actions">
            <button
              className="icon-btn success"
              onClick={() => onDecision(apr.approval_id, true)}
            >
              <Check size={15} /> Approve & Execute
            </button>
            <button
              className="icon-btn danger"
              onClick={() => onDecision(apr.approval_id, false)}
            >
              <X size={15} /> Deny
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
