const requiredFields = [
  'Address',
  'Price',
  'Beds / baths',
  'Square footage',
  'Neighborhood highlights',
  'Upgrades',
  'HOA information',
];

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
    <main style={{ fontFamily: 'Inter, Arial, sans-serif', padding: 32, maxWidth: 1100, margin: '0 auto' }}>
      <h1>Agent workspace</h1>
      <p>Current backend status: <strong>{health.status}</strong></p>

      <section style={{ marginTop: 32, padding: 24, border: '1px solid #ddd', borderRadius: 16 }}>
        <h2>MLS listing generator</h2>
        <p>Required inputs for California-safe MLS drafting:</p>
        <ul>
          {requiredFields.map((field) => <li key={field}>{field}</li>)}
        </ul>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16, marginTop: 20 }}>
          <label>Address<input style={{ display: 'block', width: '100%', marginTop: 6 }} placeholder="123 Main St, Los Angeles, CA" /></label>
          <label>Price<input style={{ display: 'block', width: '100%', marginTop: 6 }} placeholder="$1,250,000" /></label>
          <label>Beds / Baths<input style={{ display: 'block', width: '100%', marginTop: 6 }} placeholder="3 bed / 2.5 bath" /></label>
          <label>Square footage<input style={{ display: 'block', width: '100%', marginTop: 6 }} placeholder="1850" /></label>
          <label>Neighborhood highlights<textarea style={{ display: 'block', width: '100%', marginTop: 6, minHeight: 90 }} placeholder="Walkability, dining, parks" /></label>
          <label>Upgrades<textarea style={{ display: 'block', width: '100%', marginTop: 6, minHeight: 90 }} placeholder="New kitchen, updated roof, EV charger" /></label>
          <label style={{ gridColumn: '1 / -1' }}>HOA information<textarea style={{ display: 'block', width: '100%', marginTop: 6, minHeight: 90 }} placeholder="HOA dues, amenities, rules, transfer fees" /></label>
        </div>
      </section>

      <section style={{ marginTop: 32 }}>
        <h2>Backend output shape</h2>
        <ul>
          <li>MLS description</li>
          <li>Short social media version</li>
          <li>Luxury version when applicable</li>
          <li>Compliance notes</li>
          <li>Verification checklist</li>
        </ul>
      </section>
    </main>
  );
}
