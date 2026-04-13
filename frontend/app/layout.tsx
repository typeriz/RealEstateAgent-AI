import AuthShell from '../components/auth/AuthShell';
import { AuthProvider } from '../components/auth/AuthProvider';
import { ThemeProvider } from '../components/ThemeProvider';
import { Manrope, Sora } from 'next/font/google';
import './globals.css';
import styles from './layout.module.css';

const manrope = Manrope({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700', '800'],
  variable: '--font-body',
  display: 'swap',
});

const sora = Sora({
  subsets: ['latin'],
  weight: ['500', '600', '700'],
  variable: '--font-display',
  display: 'swap',
});

export const metadata = {
  title: 'RealEstateAgent AI',
  description: 'AI tools for real estate agents',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="chrome" suppressHydrationWarning>
      <body className={`${styles.body} ${manrope.variable} ${sora.variable}`}>
        <ThemeProvider>
          <AuthProvider>
            <AuthShell>{children}</AuthShell>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
