import {useState} from 'react'
import {QueryClient, QueryClientProvider} from '@tanstack/react-query'
import '../style.css'

export default function App({Component, pageProps}) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {queries: {staleTime: Infinity, gcTime: 900000, retry: 1}}
  }))
  return <QueryClientProvider client={client}><Component {...pageProps}/></QueryClientProvider>
}
