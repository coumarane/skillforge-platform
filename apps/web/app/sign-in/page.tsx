import type { Metadata } from "next";
import { SignIn } from "@/components/sign-in";
import { safeReturnPath } from "@/lib/navigation";

export const metadata: Metadata = { title: "Sign in · SkillForge" };

type Search = Promise<{ [key: string]: string | string[] | undefined }>;

function first(value: string | string[] | undefined): string | null {
  return typeof value === "string" ? value : null;
}

export default async function SignInPage({ searchParams }: { searchParams: Search }) {
  const params = await searchParams;
  return <SignIn error={first(params.login_error)} returnTo={safeReturnPath(first(params.returnTo))} />;
}
