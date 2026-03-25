import Navigation from '../components/Navigation';
import AssistantShell from '../components/assistant/AssistantShell';
import SystemChrome from '../components/SystemChrome';
import WorkflowOverlay from '../components/system/WorkflowOverlay';
import { ThemeProvider } from '../components/ThemeProvider';
import { Manrope } from 'next/font/google';
import './globals.css';
import styles from './layout.module.css';

const manrope = Manrope({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700', '800'],
});

export const metadata = {
  title: 'RealEstateAgent AI',
  description: 'AI tools for real estate agents',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <body className={styles.body} style={{ fontFamily: manrope.style.fontFamily }}>
        <ThemeProvider>
          <Navigation />
          <div className={styles.frame}>
            <SystemChrome />
            {children}
          </div>
          <WorkflowOverlay />
          <AssistantShell />
        </ThemeProvider>
      </body>
    </html>
  );
}
