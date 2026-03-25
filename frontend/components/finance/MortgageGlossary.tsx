import { glossaryTerms } from './content';
import styles from './finance.module.css';

export default function MortgageGlossary() {
  return (
    <section className={styles.referencePanel}>
      <div className={styles.panelHeader}>
        <div>
          <h2>Essential Terms & Acronyms</h2>
          <span>Fast explanations for the mortgage language clients hear every day.</span>
        </div>
      </div>

      <div className={styles.glossaryGrid}>
        {glossaryTerms.map((term) => (
          <article key={term.term} className={styles.glossaryCard}>
            <div className={styles.cardKicker}>{term.term}</div>
            <h3 className={styles.glossaryTerm}>{term.label}</h3>
            <p className={styles.glossaryBody}>{term.body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
