import { QueryProvider } from "@/components/query-provider";

export default function ExamLayout({ children }: { children: React.ReactNode }) {
  return <QueryProvider>{children}</QueryProvider>;
}
