<script lang="ts">
	import AnalysisPage from '$lib/components/analysis/AnalysisPage.svelte';
	import { t, WATER_ANALYSES } from '$lib/analysis/analysis-config';
</script>

<AnalysisPage
	utility="water"
	analyses={WATER_ANALYSES}
	title={t({ de: 'Wasser-Analysen', en: 'Water analyses' })}
/>
