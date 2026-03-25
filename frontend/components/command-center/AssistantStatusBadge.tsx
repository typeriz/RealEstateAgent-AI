import type { AssistantProviderStatus } from '@/types/dashboard';

import styles from './CommandCenter.module.css';

type Props = {
  status: AssistantProviderStatus | null;
};

export default function AssistantStatusBadge({ status }: Props) {
  if (!status) {
    return <div className={styles.statusBadge}>Loading provider</div>;
  }

  const active = status.providers.find((provider) => provider.selected);
  return (
    <div className={styles.statusBadge}>
      {active?.label || status.selected_provider} · {status.selected_model}
    </div>
  );
}
