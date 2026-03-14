const features = [
  {
    title: "Listing description generator",
    body: "Turn raw property facts into polished, compliant listing copy in seconds.",
  },
  {
    title: "Lead reply assistant",
    body: "Draft fast follow-ups to buyer and seller inquiries without sounding robotic.",
  },
  {
    title: "Compliance guardrails",
    body: "Built-in fair housing reminders help reduce risky phrasing before content goes out.",
  },
];

export default function HomePage() {
  return (
    <main style={{ fontFamily: 'Inter, Arial, sans-serif', background: '#0b1020', color: '#f4f7fb', minHeight: '100vh' }}>
      <section style={{ maxWidth: 1100, margin: '0 auto', padding: '72px 24px' }}>
        <div style={{ display: 'grid', gap: 20 }}>
          <span style={{ color: '#8fb7ff', fontWeight: 700, letterSpacing: 1 }}>REAL ESTATE AGENT AI</span>
          <h1 style={{ fontSize: 56, lineHeight: 1.05, margin: 0, maxWidth: 760 }}>
            AI tools for agents who need better marketing and faster follow-up.
          </h1>
          <p style={{ fontSize: 20, lineHeight: 1.6, maxWidth: 760, color: '#c8d2e6' }}>
            Generate listing descriptions, reply to leads, and keep content grounded in fair-housing-safe language.
          </p>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <a href="/workspace" style={{ background: '#8fb7ff', color: '#0b1020', padding: '14px 20px', borderRadius: 999, fontWeight: 700, textDecoration: 'none' }}>Open workspace</a>
            <a href="http://localhost:8000/docs" style={{ border: '1px solid #31405e', color: '#f4f7fb', padding: '14px 20px', borderRadius: 999, textDecoration: 'none' }}>API docs</a>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 18, marginTop: 48 }}>
          {features.map((feature) => (
            <div key={feature.title} style={{ background: '#121932', padding: 24, borderRadius: 20, border: '1px solid #222d4a' }}>
              <h2 style={{ marginTop: 0 }}>{feature.title}</h2>
              <p style={{ color: '#c8d2e6', lineHeight: 1.6 }}>{feature.body}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
