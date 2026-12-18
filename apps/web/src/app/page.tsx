export default function HomePage() {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

  return (
    <main style={{ maxWidth: 720, margin: "0 auto" }}>
      <h1>MOC Study DB</h1>
      <p>
        Standalone Bilingual Knowledge Base (V1) &amp; Curated Guided Courses (V2) — Slice 001
        Foundation Shell.
      </p>
      <ul>
        <li>
          API Health: <a href={`${apiBase}/api/health`}>{`${apiBase}/api/health`}</a>
        </li>
        <li>
          OpenAPI 3.1 Docs: <a href={`${apiBase}/docs`}>{`${apiBase}/docs`}</a>
        </li>
        <li>
          Taxonomy API: <a href={`${apiBase}/api/v1/taxonomy`}>{`${apiBase}/api/v1/taxonomy`}</a>
        </li>
      </ul>
    </main>
  );
}
