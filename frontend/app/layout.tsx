import AuthShell from '../components/auth/AuthShell';
import { AuthProvider } from '../components/auth/AuthProvider';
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
    <html lang="en" data-theme="chrome" suppressHydrationWarning>
      <body className={styles.body} style={{ fontFamily: manrope.style.fontFamily }}>
        <ThemeProvider>
          <AuthProvider>
            <AuthShell>{children}</AuthShell>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
