import { Card, CardBody, CardHeader } from "@/components/ui/card";
import type { ReportSnapshot, SkillListing } from "@/lib/report";

function SkillList({ title, rows, emptyLabel }: { title: string; rows: SkillListing[]; emptyLabel: string }) {
  return (
    <Card>
      <CardHeader title={title} />
      <CardBody>
        {rows.length === 0 ? <p className="text-sm text-muted">{emptyLabel}</p> : null}
        <ul className="grid gap-1 text-sm">
          {rows.map((row) => (
            <li key={row.skillKey}>
              {row.skillName}: {row.score} / {row.maxScore}
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}

export function ReportSnapshotView({
  snapshot,
  scoreLabel,
  skillsLabel,
  strengthsLabel,
  weaknessesLabel,
  commentsLabel,
  emptySkillsLabel,
}: {
  snapshot: ReportSnapshot;
  scoreLabel: string;
  skillsLabel: string;
  strengthsLabel: string;
  weaknessesLabel: string;
  commentsLabel: string;
  emptySkillsLabel: string;
}) {
  const strengths = snapshot.strengths ?? [];
  const weaknesses = snapshot.weaknesses ?? [];
  const comments = snapshot.comments ?? [];
  const showListings = snapshot.strengths != null || snapshot.weaknesses != null || Boolean(snapshot.skillListing);
  return (
    <div className="grid gap-4">
      <p className="text-lg font-semibold">
        {scoreLabel}: {snapshot.scoreTotal} / {snapshot.scoreMax}
      </p>
      <p className="text-sm text-muted">{snapshot.statement}</p>
      {snapshot.items.map((item, index) => (
        <Card key={item.itemId}>
          <CardHeader title={`Item ${index + 1}`} description={item.score == null ? undefined : `${scoreLabel}: ${item.score}`} />
          <CardBody>
            <ul className="grid gap-1 text-sm">
              {item.criteria.map((criterion) => (
                <li key={criterion.criterionKey}>
                  {criterion.criterionKey}: {criterion.score ?? "—"} / {criterion.maxScore}
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>
      ))}
      {snapshot.skillGroups.length > 0 ? (
        <Card>
          <CardHeader title={skillsLabel} />
          <CardBody>
            <ul className="grid gap-1 text-sm">
              {snapshot.skillGroups.map((group) => (
                <li key={group.skillKey}>
                  {group.skillName}: {group.score} / {group.maxScore}
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>
      ) : null}
      {showListings ? (
        <>
          {snapshot.skillListing ? <p className="text-sm text-muted">{snapshot.skillListing}</p> : null}
          <SkillList title={strengthsLabel} rows={strengths} emptyLabel={emptySkillsLabel} />
          <SkillList title={weaknessesLabel} rows={weaknesses} emptyLabel={emptySkillsLabel} />
        </>
      ) : null}
      {comments.length > 0 ? (
        <Card>
          <CardHeader title={commentsLabel} />
          <CardBody>
            <ul className="grid gap-2 text-sm">
              {comments.map((row) => (
                <li key={row.reviewId}>
                  {row.criterionKey}: {row.comments}
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}
