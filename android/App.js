import React from 'react';
import { SafeAreaView, Text, View, StyleSheet, ScrollView } from 'react-native';

const features = [
  ['01', 'Office & Samity', 'অফিস ও সমিতি'],
  ['02', 'Member records', 'সদস্য তথ্য'],
  ['03', 'Loan operations', 'ঋণ কার্যক্রম'],
  ['04', 'Savings & reports', 'সঞ্চয় ও প্রতিবেদন'],
];

export default function App() {
  return (
    <SafeAreaView style={s.page}>
      <ScrollView contentContainerStyle={s.content}>
        <View style={s.brand}>
          <View style={s.logo}><Text style={s.logoText}>SBPS</Text></View>
          <View>
            <Text style={s.eyebrow}>SOUTH BANGLA POLLI SANGSTHA</Text>
            <Text style={s.title}>SBPS Microfinance</Text>
            <Text style={s.subtitle}>মাইক্রোফাইন্যান্স ব্যবস্থাপনা</Text>
          </View>
        </View>

        <View style={s.beta}><Text style={s.betaText}>ANDROID BETA 0.1.0 · PREVIEW</Text></View>

        <View style={s.hero}>
          <Text style={s.heroTitle}>Welcome to SBPS</Text>
          <Text style={s.heroBody}>A branch-based microfinance platform for staff. This beta is an interface preview while secure sign-in and branch-server integration are being completed.</Text>
          <Text style={s.bangla}>এসবিপিএস মাইক্রোফাইন্যান্স অ্যাপের প্রাথমিক সংস্করণ</Text>
        </View>

        <Text style={s.section}>PLANNED WORKSPACES · কার্যক্রম</Text>
        {features.map(([n, en, bn]) => (
          <View style={s.feature} key={n}>
            <Text style={s.number}>{n}</Text>
            <View style={s.featureText}>
              <Text style={s.featureTitle}>{en}</Text>
              <Text style={s.featureSub}>{bn}</Text>
            </View>
            <Text style={s.soon}>COMING SOON</Text>
          </View>
        ))}

        <View style={s.warning}>
          <Text style={s.warningTitle}>Preview only — no live transactions</Text>
          <Text style={s.warningBody}>Login, API connection, member data, loan collection, savings posting and offline synchronization are not enabled in this build. Do not enter real member information or financial data.</Text>
          <Text style={s.warningBangla}>এই বিটা সংস্করণে প্রকৃত সদস্যের তথ্য বা আর্থিক লেনদেন ব্যবহার করবেন না।</Text>
        </View>
        <Text style={s.footer}>South Bangla Polli Sangstha (SBPS) · Internal testing build</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#f3f7f4' },
  content: { padding: 22, paddingTop: 34, paddingBottom: 36 },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 15 },
  logo: { width: 64, height: 64, borderRadius: 17, backgroundColor: '#146b45', alignItems: 'center', justifyContent: 'center' },
  logoText: { color: '#fff', fontWeight: '900', fontSize: 20 },
  eyebrow: { color: '#688075', fontSize: 9, fontWeight: '800', letterSpacing: 1.1 },
  title: { color: '#193329', fontSize: 21, fontWeight: '800', marginTop: 3 },
  subtitle: { color: '#60776c', fontSize: 13, marginTop: 3 },
  beta: { alignSelf: 'flex-start', backgroundColor: '#e1eee6', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 20, marginTop: 25 },
  betaText: { color: '#146b45', fontSize: 10, fontWeight: '800', letterSpacing: 0.7 },
  hero: { backgroundColor: '#146b45', borderRadius: 20, padding: 22, marginTop: 17 },
  heroTitle: { color: '#fff', fontSize: 24, fontWeight: '800' },
  heroBody: { color: '#e7f3ec', fontSize: 14, lineHeight: 21, marginTop: 10 },
  bangla: { color: '#d0e7d9', fontSize: 13, marginTop: 12 },
  section: { color: '#71847a', fontSize: 10, fontWeight: '800', letterSpacing: 1, marginTop: 28, marginBottom: 12 },
  feature: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 14, padding: 15, marginBottom: 9 },
  number: { color: '#146b45', fontWeight: '800', fontSize: 13, width: 32 },
  featureText: { flex: 1 },
  featureTitle: { color: '#243b30', fontSize: 14, fontWeight: '700' },
  featureSub: { color: '#71847a', fontSize: 12, marginTop: 3 },
  soon: { color: '#98752b', fontSize: 8, fontWeight: '800' },
  warning: { backgroundColor: '#fff8e8', borderColor: '#ead8a8', borderWidth: 1, borderRadius: 15, padding: 17, marginTop: 18 },
  warningTitle: { color: '#76551b', fontWeight: '800', fontSize: 14 },
  warningBody: { color: '#6e6042', fontSize: 12, lineHeight: 18, marginTop: 8 },
  warningBangla: { color: '#76551b', fontSize: 12, marginTop: 8 },
  footer: { color: '#829188', fontSize: 10, textAlign: 'center', marginTop: 25 },
});