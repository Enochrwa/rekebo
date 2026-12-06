import type { AppProps } from 'next/app';
import '../app/globals.css';

/** Pages Router is used for exactly one thing: the public shop page, which ships ZERO client JS
 *  (see pages/[slug].tsx). The interactive app lives in src/app (App Router). */
export default function PublicApp({ Component, pageProps }: AppProps) {
  return <Component {...pageProps} />;
}
