import { mortgageProducts } from './content';
import styles from './finance.module.css';

export default function MortgageProductCards() {
  return (
    <section className={styles.panel}>
      <div className={styles.panelHeader}>
        <div>
          <h2>Mortgage Product Cheat Sheet</h2>
          <span>Quick product framing for agent and borrower conversations.</span>
        </div>
      </div>

      <div className={styles.productGrid}>
        {mortgageProducts.map((product) => (
          <article key={product.name} className={styles.productCard}>
            <div className={styles.productBadge}>{product.bestFor}</div>
            <h3 className={styles.productTitle}>{product.name}</h3>
            <p className={styles.productBody}>{product.description}</p>
            <div className={styles.productMeta}>Down payment: {product.downPayment}</div>
            <div className={styles.productMeta}>Common use case: {product.useCase}</div>
          </article>
        ))}
      </div>
    </section>
  );
}
