"use client";

import { useParams } from "next/navigation";
import { ExamReport } from "@/components/exam-report";

export default function Page() {
  const params = useParams<{ attemptId: string }>();
  return <ExamReport attemptId={params.attemptId} />;
}
