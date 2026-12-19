import { Card, CardBody, CardHeader } from "@/components/ui/card";
import type { ReportSnapshot } from "@/lib/report";

export function ReportSnapshotView({ snapshot, scoreLabel, skillsLabel }: { snapshot: ReportSnapshot; scoreLabel: string; skillsLabel: string }) {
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
    </div>
  );
}
