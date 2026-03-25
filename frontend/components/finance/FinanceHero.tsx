import styles from './finance.module.css';

export default function FinanceHero() {
  return (
    <section className={styles.hero}>
      <div>
        <div className={styles.eyebrow}>Finance</div>
        <h1 className={styles.title}>Finance</h1>
        <p className={styles.subtitle}>Mortgage products, loan scenarios, and quick calculators for smarter client conversations.</p>
      </div>
    </section>
  );
}
