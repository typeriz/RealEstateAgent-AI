async function getHealth() {
  try {
    const response = await fetch(process.env.NEXT_PUBLIC_API_URL?.replace('/api', '') + '/api/health', { cache: 'no-store' });
    return await response.json();
  } catch {
    return { status: 'offline' };
  }
}

export default async function WorkspacePage() {
  const health = await getHealth();

  return (
    <main style={{ fontFamily: 'Inter, Arial, sans-serif', padding: 32, maxWidth: 960, margin: '0 auto' }}>
      <h1>Agent workspace</h1>
      <p>Current backend status: <strong>{health.status}</strong></p>

      <section style={{ marginTop: 32 }}>
        <h2>MVP modules</h2>
        <ul>
          <li>Listing description generation API</li>
          <li>Lead reply generation API</li>
          <li>Compliance notes returned with listing copy</li>
        </ul>
      </section>

      <section style={{ marginTop: 32 }}>
        <h2>Next build targets</h2>
        <ul>
          <li>Persist generations to Postgres</li>
          <li>Add auth and agent workspaces</li>
          <li>Connect a real LLM provider instead of templates</li>
          <li>Build billing and usage limits</li>
        </ul>
      </section>
    </main>
  );
}
