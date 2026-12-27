"""Following up on sensitive actions. None of these can approve anything."""
from uuid import UUID

from pydantic import Field

from .. import gateway, panels
from ..models import McpApproval
from ..registry import WRITE, Args, capability
from ..results import Outcome, ToolError


class ApprovalId(Args):
    approval_id: UUID = Field(description='approval.id from the answer that asked for approval')


def _row(row):
    return {**gateway.approval_info(row).model_dump(), 'tool': row.tool, 'summary': row.summary, 'changes': row.changes, 'warnings': row.warnings}


def _panel(rows):
    waits = [r for r in rows if r['status'] in ('pending', 'approved')]
    row = lambda r: panels.Row(title=r['summary'], badge=r['status'], tone={'pending': 'wait', 'approved': 'good', 'done': 'good'}.get(r['status'], ''), buttons=(  # noqa: E731
        [panels.Button(label='Look and decide', open=r['url'])] if r['status'] == 'pending' else [panels.Button(label='Run it now', ask=f'I approved "{r["summary"][:150]}". Run it now.')] if r['status'] == 'approved' else []))
    return panels.View(title='Approvals', parts=[panels.Part(heading='Waiting', rows=[row(r) for r in waits], empty='Nothing waits for you.'),
                                                 panels.Part(heading='Before', rows=[row(r) for r in rows if r not in waits][:8])])


@capability('list_approval_requests', scope='cms:read', title='List approval requests', panel=_panel)
def list_approval_requests(ctx, args: Args):
    """20 of your requests for sensitive actions, and whether each is waiting, approved, rejected, expired or done. First those that still wait,
    then this app's own, then those of your other apps, each newest first. The page Approvals shows them all."""
    rows = list(McpApproval.objects.filter(user=ctx.user)[:300])
    open_ = ('pending', 'approved')
    rows.sort(key=lambda r: (gateway.current_status(r) not in open_, r.client_name != ctx.client_name))
    return [_row(r) for r in rows[:20]]


@capability('get_approval_request', scope='cms:read', title='Check an approval request',
            panel=lambda r: panels.approval(r['summary'], r['changes'], r['warnings'], r))
def get_approval_request(ctx, args: ApprovalId):
    """Whether a person has approved one request yet."""
    row = McpApproval.objects.filter(pk=args.approval_id, user=ctx.user).first()
    if row is None:
        raise ToolError('not_found', 'There is no such approval request.')
    return _row(row)


@capability('apply_approved_action', scope='cms:read', title='Run an approved action', risk=WRITE, alone=True)
def apply_approved_action(ctx, args: ApprovalId):
    """Run a sensitive action after the user approved it on the approval page. Runs exactly what was approved, once.
    It is refused if it was not approved, expired, or if the data changed since."""
    result = gateway.apply(ctx, args.approval_id)
    return Outcome(data={'action': result.tool, 'result': result.data}, resource=result.resource, changes=result.changes,
                   warnings=result.warnings, recovery=result.recovery)
