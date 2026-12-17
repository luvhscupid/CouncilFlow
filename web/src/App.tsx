import { useEffect } from 'react'
import { startLenis } from './lib/motion'
import { nav } from './content'
import Nav from './components/Nav'
import Hero from './components/Hero'
import CouncilGraph from './components/CouncilGraph'
import Story from './components/Story'
import Compare from './components/Compare'
import Bento from './components/Bento'
import EvidenceTree from './components/EvidenceTree'
import Hosts from './components/Hosts'
import Limits from './components/Limits'
import Install from './components/Install'
import Footer from './components/Footer'

export default function App() {
  useEffect(() => startLenis(), [])
  return (
    <>
      <a className="skip" href="#content">{nav.skip}</a>
      <Nav />
      <main id="content">
        <Hero />
        <CouncilGraph />
        <Story />
        <Compare />
        <Bento />
        <EvidenceTree />
        <Hosts />
        <Limits />
        <Install />
      </main>
      <Footer />
    </>
  )
}
