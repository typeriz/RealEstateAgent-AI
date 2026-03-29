import type { AssistantProviderStatus } from '@/types/dashboard';
import { ASSISTANT_DISPLAY_NAME } from '@/lib/assistantProvider';

import styles from './CommandCenter.module.css';

type Props = {
  status: AssistantProviderStatus | null;
};

export default function AssistantStatusBadge({ status }: Props) {
  if (!status) {
    return <div className={styles.statusBadge}>Loading provider</div>;
  }

  const active = status.providers.find((provider) => provider.selected);
  const label = active?.label || (status.selected_provider === 'ollama' ? ASSISTANT_DISPLAY_NAME : 'Assistant');
  return (
    <div className={styles.statusBadge}>
      {label} · {status.selected_model}
    </div>
  );
}
