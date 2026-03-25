import styles from './TimelineItem.module.css';

export default function TimelineItem({
  title,
  description,
  meta,
}: {
  title: string;
  description?: string;
  meta?: string;
}) {
  return (
    <article className={styles.item}>
      <div className={styles.title}>{title}</div>
      {description ? <div className={styles.description}>{description}</div> : null}
      {meta ? <div className={styles.meta}>{meta}</div> : null}
    </article>
  );
}
