import { Link } from "react-router-dom";
import { PageTitle } from "@/components/ui/primitives";

export default function NoMatch() {
  return (
    <>
      <PageTitle
        title="Page not found"
        description="This page may have moved. Return to the attendance overview to continue."
      />
      <Link
        to="/"
        className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 text-sm text-white dark:text-slate-950"
      >
        Return to overview
      </Link>
    </>
  );
}
