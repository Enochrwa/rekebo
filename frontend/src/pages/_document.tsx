import { Head, Html, Main, NextScript, type DocumentProps } from 'next/document';

export default function Document(props: DocumentProps) {
  const lang = (props.__NEXT_DATA__.props as { pageProps?: { locale?: string } } | undefined)?.pageProps?.locale ?? 'rw';
  return (
    <Html lang={lang}>
      <Head />
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
