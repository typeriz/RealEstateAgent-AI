'use client';

import { useState, useRef } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import ToastStack from '@/components/ui/ToastStack';
import WalkthroughCreatorPanel from '@/components/walkthrough/WalkthroughCreatorPanel';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson } from '@/lib/api';
import type { 
  ListingStudioDraft, 
  ListingStudioImagePayload 
} from '@/types/dashboard';

import styles from './page.module.css';

async function fileToPayload(file: File): Promise<ListingStudioImagePayload> {
  const data_url = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.readAsDataURL(file);
  });

  return {
    filename: file.name,
    content_type: file.type || 'image/jpeg',
    data_url,
  };
}

export default function NewListingPage() {
  const router = useRouter();
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState<ListingStudioDraft | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  
  const [form, setForm] = useState({
    address: '',
    city: 'Los Angeles',
    neighborhood: '',
    price: '1250000',
    property_type: 'Single-family home',
    hoa_information: 'No HOA',
    tone: 'modern, confident, warm',
    broker_notes: '',
    bedrooms: '',
    bathrooms: '',
    square_feet: '',
    lot_size_sqft: '',
  });

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    const { name, value } = e.target;
    setForm(prev => ({ ...prev, [name]: value }));
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setFiles(Array.from(e.target.files));
    }
  };

  const handleGenerateDraft = async () => {
    if (files.length === 0) {
      notifyError('Please upload at least one property photo to generate a draft.');
      return;
    }
    if (!form.address || !form.price) {
      notifyError('Address and Price are required for draft generation.');
      return;
    }

    setLoading(true);
    try {
      const images = await Promise.all(files.map(fileToPayload));
      const result = await sendJson<ListingStudioDraft>('/listings/drafts/from-images', {
        ...form,
        price: Number(form.price),
        bedrooms: form.bedrooms ? Number(form.bedrooms) : null,
        bathrooms: form.bathrooms ? Number(form.bathrooms) : null,
        square_feet: form.square_feet ? Number(form.square_feet) : null,
        lot_size_sqft: form.lot_size_sqft ? Number(form.lot_size_sqft) : null,
        images,
      });
      setDraft(result);
      notifySuccess('Draft generated! Review the portal copy and property facts.');
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Failed to generate draft.');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveListing = async () => {
    if (!draft) return;

    setSaving(true);
    try {
      const response = await sendJson<{ id: number }>('/listings/drafts/commit', {
        address: form.address,
        city: form.city,
        neighborhood: form.neighborhood || 'Market area',
        price: Number(form.price),
        property_type: draft.facts.property_type,
        bedrooms: draft.facts.bedrooms,
        bathrooms: draft.facts.bathrooms,
        square_feet: draft.facts.square_feet,
        lot_size_sqft: draft.facts.lot_size_sqft,
        hoa_information: form.hoa_information,
        tone: form.tone,
        image_urls: draft.image_urls,
        features: draft.facts.features,
        upgrades: draft.facts.upgrades,
        neighborhood_highlights: draft.facts.neighborhood_highlights,
        mls_description: draft.mls_description,
        social_version: draft.social_version,
        luxury_version: draft.luxury_version,
        status: 'available',
      });
      
      notifySuccess('Listing created successfully!');
      router.push(`/listings/${response.id}`);
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Failed to save listing.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      
      <header className={styles.header}>
        <div className={styles.eyebrow}>Inventory Creation</div>
        <h1 className={styles.title}>New Property Listing</h1>
        <p className={styles.subtitle}>
          Use our AI-powered Zillow Creator to turn photos and notes into portal-ready copy in seconds.
        </p>
      </header>

      <div className={styles.grid}>
        <section className={styles.card}>
          <div className={styles.cardTitle}>Property Details</div>
          
          <div className={styles.formGrid}>
            <div className={`${styles.inputGroup} ${styles.fullWidth}`}>
              <label className={styles.label} htmlFor="listing-address">Address</label>
              <input 
                id="listing-address"
                className={styles.input} 
                name="address" 
                value={form.address} 
                onChange={handleInputChange} 
                placeholder="123 Luxury Way, Beverly Hills, CA"
              />
            </div>
            
            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-city">City</label>
              <input 
                id="listing-city"
                className={styles.input} 
                name="city" 
                value={form.city} 
                onChange={handleInputChange}
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-neighborhood">Neighborhood</label>
              <input 
                id="listing-neighborhood"
                className={styles.input} 
                name="neighborhood" 
                value={form.neighborhood} 
                onChange={handleInputChange}
                placeholder="e.g. Platinum Triangle"
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-price">List Price</label>
              <input 
                id="listing-price"
                className={styles.input} 
                name="price" 
                type="number"
                value={form.price} 
                onChange={handleInputChange}
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-property-type">Property Type</label>
              <select 
                id="listing-property-type"
                className={styles.select} 
                name="property_type" 
                value={form.property_type} 
                onChange={handleInputChange}
              >
                <option>Single-family home</option>
                <option>Condo</option>
                <option>Townhouse</option>
                <option>Multi-family</option>
                <option>Land</option>
              </select>
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-bedrooms">Verified Bedrooms</label>
              <input 
                id="listing-bedrooms"
                className={styles.input} 
                name="bedrooms" 
                type="number"
                value={form.bedrooms} 
                onChange={handleInputChange}
                placeholder="Optional"
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-bathrooms">Verified Bathrooms</label>
              <input 
                id="listing-bathrooms"
                className={styles.input} 
                name="bathrooms" 
                type="number"
                step="0.5"
                value={form.bathrooms} 
                onChange={handleInputChange}
                placeholder="Optional"
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-square-feet">Square Feet</label>
              <input 
                id="listing-square-feet"
                className={styles.input} 
                name="square_feet" 
                type="number"
                value={form.square_feet} 
                onChange={handleInputChange}
                placeholder="Optional"
              />
            </div>

            <div className={styles.inputGroup}>
              <label className={styles.label} htmlFor="listing-hoa-information">HOA Information</label>
              <input 
                id="listing-hoa-information"
                className={styles.input} 
                name="hoa_information" 
                value={form.hoa_information} 
                onChange={handleInputChange}
              />
            </div>

            <div className={`${styles.inputGroup} ${styles.fullWidth}`}>
              <label className={styles.label} htmlFor="listing-broker-notes">Broker Notes & Staging Cues</label>
              <textarea 
                id="listing-broker-notes"
                className={styles.textarea} 
                name="broker_notes" 
                value={form.broker_notes} 
                onChange={handleInputChange}
                placeholder="Mention upgrades, views, schools, or any specific details for the AI to emphasize..."
              />
            </div>

            <div className={`${styles.inputGroup} ${styles.fullWidth}`}>
              <label className={styles.label} htmlFor="property-photos-input">Property Photos</label>
              <input 
                id="property-photos-input"
                type="file" 
                multiple 
                accept="image/*" 
                className={styles.fileInput} 
                ref={fileInputRef}
                onChange={handleFileChange}
              />
              <button
                type="button"
                className={styles.fileZone}
                onClick={() => fileInputRef.current?.click()}
              >
                <div className={styles.filePlaceholder}>
                  <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                  </svg>
                  <span>Click to upload property highlights</span>
                </div>
              </button>
              <div className={styles.fileChips}>
                {files.map((file) => (
                  <span key={file.name} className={styles.chip}>{file.name}</span>
                ))}
              </div>
            </div>
          </div>

          <div className={styles.actions}>
            <Link href="/workspace" className={styles.secondaryButton}>Back to Workspace</Link>
            <button 
              className={styles.primaryButton} 
              onClick={handleGenerateDraft}
              disabled={loading || files.length === 0}
            >
              {loading ? 'Generating Draft...' : 'Generate AI Draft'}
            </button>
          </div>
        </section>

        <aside className={`${styles.card} ${styles.previewCard}`}>
          <div className={styles.cardTitle}>
            Portal Draft Preview
            {draft && <button className={styles.inlineActionButton} onClick={handleSaveListing} disabled={saving}>Save to Inventory</button>}
          </div>

          {!draft ? (
            <div className={styles.previewEmpty}>
              <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              <p>Upload photos and fill in property details to see the AI-generated draft here.</p>
            </div>
          ) : (
            <div className={styles.draftOutput}>
              <div className={styles.draftHeadline}>{draft.headline}</div>
              
              <div className={styles.factGrid}>
                <div className={styles.factItem}>
                  <span className={styles.factLabel}>Bedrooms</span>
                  <span className={styles.factValue}>{draft.facts.bedrooms ?? '--'}</span>
                </div>
                <div className={styles.factItem}>
                  <span className={styles.factLabel}>Bathrooms</span>
                  <span className={styles.factValue}>{draft.facts.bathrooms ?? '--'}</span>
                </div>
                <div className={styles.factItem}>
                  <span className={styles.factLabel}>Sq Ft</span>
                  <span className={styles.factValue}>{draft.facts.square_feet?.toLocaleString() ?? '--'}</span>
                </div>
                <div className={styles.factItem}>
                  <span className={styles.factLabel}>Lot Size</span>
                  <span className={styles.factValue}>{draft.facts.lot_size_sqft?.toLocaleString() ?? '--'}</span>
                </div>
              </div>

              <div className={styles.copyArea}>
                <span className={styles.copyLabel}>MLS Description</span>
                <p className={styles.copyText}>{draft.mls_description}</p>
              </div>

              <div className={styles.copyArea}>
                <span className={styles.copyLabel}>Zillow Summary</span>
                <p className={styles.copyText}>{draft.zillow_description}</p>
              </div>

              <div className={styles.copyArea}>
                <span className={styles.copyLabel}>Key Features extracted</span>
                <p className={styles.copyText}>{draft.facts.features.join(', ')}</p>
              </div>
            </div>
          )}
        </aside>
      </div>

      <WalkthroughCreatorPanel
        propertyAddress={form.address}
        title="Create 3D walkthrough"
      />
    </main>
  );
}
