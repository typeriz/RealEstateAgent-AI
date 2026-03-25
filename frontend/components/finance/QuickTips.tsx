import { quickTips } from './content';
import styles from './finance.module.css';

export default function QuickTips() {
  return (
    <section className={styles.referencePanel}>
      <div className={styles.panelHeader}>
        <div>
          <h2>Pro Tips</h2>
          <span>High-signal talking points for mortgage strategy and client education.</span>
        </div>
      </div>

      <div className={styles.tipsGrid}>
        {quickTips.map((tip) => (
          <article key={tip.title} className={styles.tipCard}>
            <h3 className={styles.tipTitle}>{tip.title}</h3>
            <p className={styles.tipBody}>{tip.body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
