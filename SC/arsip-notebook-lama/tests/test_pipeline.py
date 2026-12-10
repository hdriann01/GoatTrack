"""Fixture sintetis sementara untuk menguji kode; bukan data penelitian."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import sys
import unittest

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from goattrack_core import AXES, VALID_LABELS, FEATURE_COLUMNS, fnv1a_file
from goattrack_dataset import (load_capture, audit_metadata, load_sync, annotation_grid,
    intervals_to_grid, load_annotations, preparation_reasons, build_features,
    export_preparation, validate_grid, read_json, write_json)
from goattrack_model import (load_export, make_folds, episode_set, search_models,
    freeze_selection, evaluate_test, save_test_evaluation, frame_sha256, class_scores)
from goattrack_model import resume_selection
from goattrack_dataset import session_timing, ensure_session_templates, load_session
from goattrack_model import validate_holdout
from goattrack_split import split_prepared_dataset, episode_components, purge_mask


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.fixture_root = (ROOT / 'tests' / '_tmp').resolve()
        self.fixture_root.mkdir(exist_ok=True)
        self.temp = TemporaryDirectory(prefix='goattrack_test_fixture_', dir=self.fixture_root)
        self.folder = Path(self.temp.name).resolve()
        # Cleanup remains limited to this explicitly created test directory.
        self.assertTrue(self.folder.name.startswith('goattrack_test_fixture_'))
        self.assertTrue(self.folder.is_relative_to(self.fixture_root))
        self.settings = read_json(ROOT / 'config/eksperimen.json')
        self.settings['cv_jobs'] = 1

    def tearDown(self):
        self.assertTrue(self.folder.name.startswith('goattrack_test_fixture_'))
        self.assertTrue(self.folder.is_relative_to(self.fixture_root))
        self.temp.cleanup()

    def capture(self):
        path = self.folder / 'TEST_FIXTURE.csv'
        rng = np.random.default_rng(21)
        n = 1000
        data = pd.DataFrame({'sample_index': np.arange(1, n+1), 'timestamp_ms': 1000 + np.arange(n)*40})
        data['recorded_at'] = [(pd.Timestamp('2026-11-10T08:00:00+08:00') + pd.Timedelta(milliseconds=int(t))).isoformat(timespec='milliseconds') for t in np.arange(n)*40]
        for axis in AXES: data[axis] = rng.normal(0, 1, n)
        data.to_csv(path, index=False)
        meta = {'firmware': 'UNIT_TEST_FIXTURE', 'state': 'ERROR_VERIFY', 'samples_read': n,
            'device_id':'FIXTURE-DEVICE','acc_units':'g','gyro_units':'deg/s',
            'samples_written': n, 'expected_bytes': path.stat().st_size, 'expected_fnv1a32': fnv1a_file(path),
            'first_sample_ms': 1000, 'last_sample_ms': 1000 + (n-1)*40,
            'write_error': 'false', 'capture_error': 'false', 'time_valid': 'true',
            'storage_verified': 'false', 'reread_rows': 0, 'reread_bytes': 0}
        meta_path = path.with_name(path.stem + '_META.txt')
        meta_path.write_text('\n'.join(f'{k}={v}' for k,v in meta.items()), encoding='utf-8')
        settings = {**self.settings, 'planned_capture_hours': .01}
        data, qc, gaps = load_capture(path, settings)
        markers = pd.DataFrame([
            ['FIXTURE', 'awal', 1000, 0, 'Anchor'],
            ['FIXTURE', 'tengah', 21000, 20, 'Check'],
            ['FIXTURE', 'akhir', 40960, 39.96, 'Anchor']],
            columns=['session_id', 'marker_id', 'sensor_timestamp_ms', 'video_time_s', 'role'])
        marker_path = self.folder / 'markers.csv'; markers.to_csv(marker_path, index=False)
        data, sync, table = load_sync(marker_path, data, 'FIXTURE')
        return path, meta_path, data, qc, sync, table, settings

    def test_two_anchor_preview_cannot_make_annotations_or_export(self):
        _, _, data, qc, sync, table, settings = self.capture()
        markers = pd.read_csv(self.folder/'markers.csv')
        markers = markers.loc[markers['role'].str.lower().eq('anchor')]
        path = self.folder/'preview_markers.csv'
        markers.to_csv(path,index=False)
        original = path.read_bytes()
        with self.assertRaises(ValueError):load_sync(path,data,'FIXTURE')
        preview_data, preview, _ = load_sync(path,data,'FIXTURE',allow_anchor_only=True)
        self.assertTrue(preview['preview_only'])
        self.assertEqual(preview['independent_checks'],0)
        self.assertEqual(path.read_bytes(),original)
        self.assertIn('video_time_s',preview_data)
        with self.assertRaises(ValueError):annotation_grid(preview_data,preview,'FIXTURE')
        with self.assertRaises(ValueError):
            export_preparation(self.folder,{},settings,{},qc,{},preview,pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),[])
        _, verified_structure, _ = load_sync(self.folder/'markers.csv',data,'FIXTURE')
        self.assertFalse(verified_structure['preview_only'])

    def test_qc_proof_and_original_meta_unchanged(self):
        path, meta_path, data, qc, sync, table, settings = self.capture()
        original = meta_path.read_bytes()
        proof = audit_metadata(path, qc, self.folder/'proof.json')
        self.assertTrue(proof['computer_verified'])
        self.assertFalse(proof['device_verified'])
        self.assertEqual(proof['device_state_original'], 'ERROR_VERIFY')
        self.assertEqual(meta_path.read_bytes(), original)
        meta_path.write_bytes(original.replace(b'expected_bytes=', b'wrong_expected_bytes='))
        failed = audit_metadata(path, qc, self.folder/'failed_proof.json')
        self.assertFalse(failed['accepted'])
        self.assertEqual(qc['rows'], 1000)

    def test_offline_checkpoint_prefix_tail_and_tamper(self):
        path, meta_path, data, qc, sync, table, settings = self.capture()
        raw_data = data[['sample_index', 'timestamp_ms', *AXES]]
        raw_data.to_csv(path, index=False)
        prefix = b''.join(path.read_bytes().splitlines(keepends=True)[:901])
        value = 2166136261
        for b in prefix: value = ((value ^ b)*16777619)&0xffffffff
        meta = {'firmware':'GoatTrack_Logger_12H_Offline_v4', 'state':'RECORDING',
            'device_id':'FIXTURE-DEVICE','time_source':'esp_timer_since_boot',
            'time_valid':'false','calendar_time_available':'false','acc_units':'g','gyro_units':'deg/s',
            'samples_read':900,'samples_written':900,'first_sample_ms':1000,'last_sample_ms':36960,
            'expected_bytes':len(prefix),'expected_fnv1a32':f'{value:08X}',
            'metadata_checkpoint_ms':60000,'write_interval_ms':1000,
            'write_error':'false','capture_error':'false','metadata_error':'false','storage_verified':'false'}
        meta_path.write_text('\n'.join(f'{k}={v}' for k,v in meta.items()),encoding='utf-8')
        original = meta_path.read_bytes()
        _, qc, _ = load_capture(path, settings)
        proof = audit_metadata(path,qc,self.folder/'offline.json')
        self.assertTrue(proof['accepted']); self.assertFalse(proof['device_verified'])
        self.assertFalse(proof['full_file_matches_device_expected'])
        self.assertEqual(proof['checkpoint']['tail_rows'],100)
        self.assertTrue(proof['checkpoint']['verified'])
        self.assertFalse(proof['checkpoint']['tail_verified_against_device_expected'])
        self.assertEqual(meta_path.read_bytes(),original)
        grid=annotation_grid(data,sync,'FIXTURE')
        annotation_path=self.folder/'offline_annotations.csv'
        self.annotations(grid).to_csv(annotation_path,index=False)
        annotations=load_annotations(annotation_path,grid)
        config={'session_id':'FIXTURE','role':'train','source_kind':'real_field','goat_id':'FIXTURE-GOAT','device_id':'FIXTURE-DEVICE',
            'qc_reviewed':True,'sync_reviewed':True,'sync_uncertainty_s':.1,'groups_reviewed':True}
        reasons=preparation_reasons(config,settings,qc,proof,sync,table,annotations)
        self.assertTrue(any('rekaman terputus' in r for r in reasons))
        config.update(interrupted_capture_reviewed=True,interrupted_capture_notes='Fixture review')
        self.assertEqual(preparation_reasons(config,settings,qc,proof,sync,table,annotations),[])
        features,rejected=build_features(data,annotations,sync,config,settings)
        destination=export_preparation(self.folder,config,settings,
            {'csv_path':path,'video_path':self.folder/'FIXTURE.mp4'},qc,proof,sync,table,annotations,features,rejected,[])
        _,loaded_report=load_export(destination,'train')
        self.assertIsNone(loaded_report['recording_start_at'])
        self.assertEqual(loaded_report['session_timing']['basis'],'unavailable')
        changed=path.read_bytes().replace(b'0.',b'1.',1);path.write_bytes(changed)
        _, changed_qc, _=load_capture(path,settings)
        self.assertFalse(audit_metadata(path,changed_qc,self.folder/'tampered.json')['accepted'])
        path.write_bytes(raw_data.to_csv(index=False).encode())
        meta['last_sample_ms']=1000
        meta_path.write_text('\n'.join(f'{k}={v}' for k,v in meta.items()),encoding='utf-8')
        self.assertFalse(audit_metadata(path,qc,self.folder/'bad_time.json')['accepted'])

    def test_ten_hour_offline_firmware_requires_matching_verification(self):
        path, meta_path, data, _, _, _, settings = self.capture()
        data[['sample_index', 'timestamp_ms', *AXES]].to_csv(path, index=False)
        _, qc, _ = load_capture(path, settings)
        meta = {'firmware':'GoatTrack_Logger_10H_Offline_v4', 'state':'COMPLETE',
            'device_id':'FIXTURE-DEVICE', 'time_source':'esp_timer_since_boot',
            'time_valid':'false', 'calendar_time_available':'false',
            'acc_units':'g', 'gyro_units':'deg/s', 'planned_duration_ms':36000000,
            'samples_read':qc['rows'], 'samples_written':qc['rows'],
            'first_sample_ms':qc['first_sample_ms'], 'last_sample_ms':qc['last_sample_ms'],
            'expected_bytes':qc['bytes'], 'expected_fnv1a32':fnv1a_file(path),
            'reread_rows':qc['rows'], 'reread_bytes':qc['bytes'],
            'reread_fnv1a32':fnv1a_file(path), 'storage_verified':'true',
            'write_error':'false', 'capture_error':'false', 'metadata_error':'false'}
        def save_meta():
            meta_path.write_text('\n'.join(f'{k}={v}' for k,v in meta.items()), encoding='utf-8')
        save_meta()
        original = meta_path.read_bytes()
        proof = audit_metadata(path, qc, self.folder/'ten_hour.json')
        self.assertTrue(proof['device_verified'])
        self.assertTrue(proof['accepted'])
        self.assertEqual(meta_path.read_bytes(), original)
        meta['expected_fnv1a32'] = '00000000'
        save_meta()
        self.assertFalse(audit_metadata(path, qc, self.folder/'ten_hour_bad_hash.json')['accepted'])
        meta['expected_fnv1a32'] = fnv1a_file(path)
        meta['firmware'] = 'UNRECOGNIZED_OFFLINE_FIRMWARE'
        save_meta()
        self.assertFalse(audit_metadata(path, qc, self.folder/'unknown_offline.json')['accepted'])

    def test_manual_time_is_separate_and_required_only_for_holdout(self):
        qc={'calendar_column_available':False,'sample_span_s':36000}
        self.assertIsNone(session_timing({},qc)['start_at'])
        config={'recording_date':'2026-11-07','observed_start_at':'2026-11-07T08:00:00+08:00',
            'observed_start_uncertainty_s':600,'observed_time_reviewed':True,
            'observed_time_notes':'Fixture: manual start +/- 10 minutes'}
        timing=session_timing(config,qc)
        self.assertEqual(timing['basis'],'manual_observation')
        self.assertEqual(timing['end_at'],'2026-11-07T18:00:00+08:00')
        train=self.learning_frame(31,'FIXTURE-TRAIN');test=self.learning_frame(32,'FIXTURE-TEST')
        base={'goat_id':'FIXTURE-GOAT','parameters':self.settings}
        a={**base,'role':'train','session_id':'A','qc':{'source_sha256':'A'},
            'session_timing':timing,'recording_start_at':timing['start_at'],'recording_end_at':timing['end_at']}
        later=session_timing({**config,'recording_date':'2026-11-08','observed_start_at':'2026-11-08T08:00:00+08:00'},qc)
        b={**base,'role':'test','session_id':'B','qc':{'source_sha256':'B'},
            'session_timing':later,'recording_start_at':later['start_at'],'recording_end_at':later['end_at']}
        validate_holdout(train,a,test,b)
        with self.assertRaises(ValueError):validate_holdout(train,{**a,'session_timing':session_timing({},qc)},test,b)
        with self.assertRaises(ValueError):session_timing({**config,'observed_start_uncertainty_s':None},qc)
        close=session_timing({**config,'observed_start_at':'2026-11-07T18:05:00+08:00'},qc)
        with self.assertRaises(ValueError):validate_holdout(train,a,test,{**b,'session_timing':close,
            'recording_start_at':close['start_at'],'recording_end_at':close['end_at']})

    def test_ten_hour_duration_threshold_keeps_actual_span(self):
        _,_,_,qc,sync,table,settings=self.capture()
        audit={'accepted':True,'device_id_original':'FIXTURE-DEVICE'}
        config={'source_kind':'real_field','goat_id':'FIXTURE-GOAT','device_id':'FIXTURE-DEVICE'}
        ten={**qc,'sample_span_s':38142.796}
        self.assertFalse(any('Durasi' in r for r in preparation_reasons(config,self.settings,ten,audit,sync,table,None)))
        short={**qc,'sample_span_s':35994.9}
        self.assertTrue(any('10 jam' in r for r in preparation_reasons(config,self.settings,short,audit,sync,table,None)))

    def annotations(self, grid):
        intervals = [
            (0,3,'Berjalan','E1'), (3,5,'Berkelahi','E2'),
            (5,7.5,'Makan/Merumput','E3'), (7.5,10,'Berlari','E4'),
            (10,12,'Makan/Merumput','E5'), (12,13.5,'Berjalan','E6'), (13.5,15,'Berkelahi','E7'),
            (15,20,'Tidak Aktif','E8'), (20,25,'Berlari','E9'), (25,30,'Berkelahi','E10'),
            (30,35,'Makan/Merumput','E11')]
        frame = pd.DataFrame([{'session_id':'FIXTURE', 'start_time':str(a), 'end_time':str(b),
            'label':label, 'episode_id':episode, 'reviewed':'True'} for a,b,label,episode in intervals])
        return intervals_to_grid(frame, grid)

    def test_dominant_duration_tie_and_no_fixed_majority_threshold(self):
        _, _, data, _, sync, _, _ = self.capture()
        grid = annotation_grid(data, sync, 'FIXTURE')
        annotations = self.annotations(grid)
        self.assertEqual(annotations.iloc[0]['label'], 'Berjalan')
        self.assertEqual(annotations.iloc[1]['label'], 'AMBIGU/DROP')
        self.assertEqual(annotations.iloc[2]['label'], 'Makan/Merumput')
        self.assertAlmostEqual(float(annotations.iloc[2]['dominant_fraction']), .4)
        self.assertEqual(json.loads(annotations.iloc[0]['episode_refs']), ['E1','E2'])
        self.assertTrue(annotations['reviewed'].eq('True').all())
        changed = grid.copy(); changed.at[0,'end_time']='00:00:06'
        with self.assertRaises(ValueError):validate_grid(changed, grid)

    def test_fixed_window_features_export_and_duration_gate(self):
        path, meta_path, data, qc, sync, table, settings = self.capture()
        grid = annotation_grid(data, sync, 'FIXTURE')
        annotation_path = self.folder/'anotasi.csv'
        self.annotations(grid).to_csv(annotation_path,index=False)
        annotations = load_annotations(annotation_path,grid)
        audit = audit_metadata(path,qc,self.folder/'proof.json')
        config={'session_id':'FIXTURE','role':'train','goat_id':'FIXTURE-GOAT','device_id':'FIXTURE-DEVICE',
                'source_kind':'real_field','qc_reviewed':True,'sync_reviewed':True,'sync_uncertainty_s':.1,
                'groups_reviewed':True,'recording_date':'2026-11-10','unit_test_fixture':True}
        reasons=preparation_reasons(config,settings,qc,audit,sync,table,annotations)
        self.assertEqual(reasons,[])
        production_reasons=preparation_reasons(config,self.settings,qc,audit,sync,table,annotations)
        self.assertTrue(any('Durasi' in r for r in production_reasons))
        features,rejected=build_features(data,annotations,sync,config,settings)
        self.assertEqual(len(features),6)
        self.assertEqual(set(features['label']),set(VALID_LABELS))
        self.assertTrue(features['n_samples'].eq(125).all())
        self.assertEqual(len(FEATURE_COLUMNS),40)
        destination=export_preparation(self.folder,config,settings,{'csv_path':path,'video_path':self.folder/'FIXTURE.mp4'},
            qc,audit,sync,table,annotations,features,rejected,[])
        loaded,report=load_export(destination,'train')
        self.assertEqual(len(loaded),6)
        with self.assertRaises(ValueError):load_export(destination,'test')
        edited=features.copy();edited.at[0,'ax_mean']+=1;edited.to_csv(destination/'fitur_window.csv',index=False)
        with self.assertRaises(ValueError):load_export(destination,'train')

    def test_reusable_session_templates_and_nested_source_paths(self):
        a=ensure_session_templates(self.folder,{'session_id':'SESSION_A','role':'train'})
        a['sync'].write_text('session_id,marker_id,sensor_timestamp_ms,video_time_s,role\nSESSION_A,tap,1000,0,anchor\n',encoding='utf-8')
        original=a['sync'].read_bytes()
        b=ensure_session_templates(self.folder,{'session_id':'SESSION_B','role':'train'})
        self.assertNotEqual(a['folder'],b['folder'])
        self.assertEqual(len(pd.read_csv(b['sync'])),0)
        self.assertEqual(ensure_session_templates(self.folder,{'session_id':'SESSION_A','role':'train'})['sync'].read_bytes(),original)
        with self.assertRaises(ValueError):ensure_session_templates(self.folder,{'session_id':'../BAD','role':'train'})
        source=self.folder/'data/train/SESSION_A/source.csv';source.parent.mkdir(parents=True)
        source.write_text('fixture only',encoding='utf-8')
        write_json(self.folder/'config/sesi_train.json',{'session_id':'SESSION_A','role':'train','source_kind':'real_field','csv_path':'','video_path':''})
        _,paths=load_session(self.folder,'train')
        self.assertEqual(paths['csv_path'],source.resolve())
        self.assertIsNone(paths['video_path'])
        second=self.folder/'data/train/SESSION_B/source.csv';second.parent.mkdir(parents=True)
        second.write_text('fixture only',encoding='utf-8')
        with self.assertRaises(ValueError):load_session(self.folder,'train')

    def learning_frame(self,seed,session):
        rng=np.random.default_rng(seed);rows=[]
        for episode in range(30):
            label=VALID_LABELS[episode%5]
            for offset in range(4):
                i=episode*4+offset
                row={'session_id':session,'window_id':f'W{i:06d}','episode_id':f'E{episode:03d}',
                    'episode_refs':json.dumps([f'E{episode:03d}']), 'label':label,
                    'window_start_s':i*5.,'window_end_s':(i+1)*5.,
                    'first_sample_index':i*125+1,'last_sample_index':(i+1)*125,'n_samples':125,
                    'window_signal_sha256':hashlib.sha256(f'UNIT_TEST_FIXTURE:{seed}:{i}'.encode()).hexdigest()}
                row.update(dict(zip(FEATURE_COLUMNS,rng.normal((episode%5)*4,.1,40))))
                rows.append(row)
        return pd.DataFrame(rows)

    def test_connected_episodes_are_indivisible(self):
        frame = pd.DataFrame({'episode_refs':['["A", "B"]','["B", "C"]','["C"]','["D"]']})
        groups = episode_components(frame)
        self.assertEqual(len(set(groups[:3])), 1)
        self.assertNotEqual(groups[0], groups[3])

    def test_one_export_split_selection_resume_and_evaluation(self):
        source = self.learning_frame(12, 'FIXTURE-SOURCE')
        report = {'role':'dataset','goat_id':'FIXTURE-GOAT','session_id':'FIXTURE-SOURCE',
            'feature_sha256':'fixture-source', 'qc':{'source_sha256':'fixture-original','sample_span_s':600},
            'recording_start_at':None, 'recording_end_at':None,
            'parameters':self.settings, '_loaded_frame_sha256':frame_sha256(source)}
        train, tr, test, te, manifest = split_prepared_dataset(source, report, self.settings)
        other = split_prepared_dataset(source, report, self.settings)
        pd.testing.assert_frame_equal(manifest, other[4])
        self.assertFalse(episode_set(train) & episode_set(test))
        self.assertTrue(purge_mask(train, test, self.settings['purge_seconds']).all())
        self.assertEqual(set(train['label']), set(VALID_LABELS))
        self.assertEqual(set(test['label']), set(VALID_LABELS))
        self.assertEqual(len(manifest), len(source))
        self.assertGreater(int(manifest['split'].eq('purged').sum()), 0)
        self.assertEqual(tr['feature_sha256'], te['feature_sha256'])
        validate_holdout(train, tr, test, te)
        with self.assertRaises(ValueError):
            split_prepared_dataset(source, report, {**self.settings,'test_fraction':1})
        too_few = source.loc[source['episode_id'].isin(source['episode_id'].unique()[:10])].copy()
        with self.assertRaises(ValueError):
            split_prepared_dataset(too_few, {**report,'_loaded_frame_sha256':frame_sha256(too_few)}, self.settings)
        folds, fold_manifest, _ = make_folds(train, 3, 42, 5)
        specs={
            'random_forest':(RandomForestClassifier(n_estimators=10,random_state=42,n_jobs=1),{'max_depth':[4]}),
            'decision_tree':(DecisionTreeClassifier(random_state=42),{'max_depth':[4]}),
            'svm':(Pipeline([('scaler',StandardScaler()),('classifier',SVC())]),{'classifier__C':[1]}),
            'knn':(Pipeline([('scaler',StandardScaler()),('classifier',KNeighborsClassifier(weights='distance'))]),{'classifier__n_neighbors':[3]})}
        searches, summary = search_models(train, folds, self.settings, specs)
        for key in ['svm','knn']:
            self.assertEqual(searches[key].best_estimator_.named_steps['scaler'].n_samples_seen_,len(train))
        folder, selection = freeze_selection(self.folder, searches, summary, train, tr, self.settings, fold_manifest, manifest)
        self.assertTrue((folder/'pembagian_window.csv').is_file())
        resumed = resume_selection(folder, train, tr, self.settings)
        self.assertEqual(selection['selected_model'],resumed['selected_model'])
        evaluation = evaluate_test(folder,train,tr,test,te)
        self.assertEqual(len(evaluation['metrics']),5)
        output = save_test_evaluation(folder,evaluation)
        self.assertIn('Pengujian internal',read_json(output/'laporan_test.json')['scope'])
        tampered=test.copy();tampered.at[0,'ax_mean']+=1
        with self.assertRaises(ValueError):
            evaluate_test(folder,train,tr,tampered,{**te,'_loaded_frame_sha256':frame_sha256(tampered)})
        changed_manifest=manifest.copy();changed_manifest.at[0,'split']='test'
        changed_manifest.to_csv(folder/'pembagian_window.csv',index=False)
        with self.assertRaises(ValueError):
            resume_selection(folder,train,tr,self.settings)

    def test_neutral_dataset_session_and_templates(self):
        cfg={'session_id':'SESSION-ANY','role':'dataset','source_kind':'real_field','csv_path':'','video_path':''}
        source=self.folder/'data/rekaman/SESSION-ANY/source.csv';source.parent.mkdir(parents=True)
        source.write_text('fixture only',encoding='utf-8')
        write_json(self.folder/'config/sesi.json',cfg)
        loaded, paths=load_session(self.folder)
        self.assertEqual(loaded['role'],'dataset')
        self.assertEqual(paths['csv_path'],source.resolve())
        templates=ensure_session_templates(self.folder,cfg)
        self.assertEqual(templates['folder'],self.folder/'template/rekaman/SESSION-ANY')

    def test_selection_four_models_scaling_and_independent_holdout(self):
        train=self.learning_frame(1,'FIXTURE-TRAIN');test=self.learning_frame(2,'FIXTURE-TEST')
        folds,manifest,groups=make_folds(train,3,42,5)
        for a,b in folds:
            self.assertFalse(episode_set(train.iloc[a]) & episode_set(train.iloc[b]))
            for left,right in train.iloc[b][['window_start_s','window_end_s']].itertuples(index=False,name=None):
                self.assertFalse(((train.iloc[a]['window_start_s'] < right+5-1e-8)&(train.iloc[a]['window_end_s'] > left-5+1e-8)).any())
        specs={
            'random_forest':(RandomForestClassifier(n_estimators=10,random_state=42,n_jobs=1),{'max_depth':[4]}),
            'decision_tree':(DecisionTreeClassifier(random_state=42),{'max_depth':[4]}),
            'svm':(Pipeline([('scaler',StandardScaler()),('classifier',SVC())]),{'classifier__C':[1]}),
            'knn':(Pipeline([('scaler',StandardScaler()),('classifier',KNeighborsClassifier(weights='distance'))]),{'classifier__n_neighbors':[3]})}
        searches,summary=search_models(train,folds,self.settings,specs)
        self.assertEqual(set(searches),set(specs))
        for key in ['svm','knn']:
            self.assertEqual(searches[key].best_estimator_.named_steps['scaler'].n_samples_seen_,len(train))
        report={'role':'train','goat_id':'FIXTURE-GOAT','session_id':'FIXTURE-TRAIN',
            'feature_sha256':'fixture-train','qc':{'source_sha256':'fixture-source-train'},
            'recording_start_at':'2026-11-10T00:00:00+08:00','recording_end_at':'2026-11-10T00:10:00+08:00',
            'parameters':self.settings,'_loaded_frame_sha256':frame_sha256(train),'unit_test_fixture':True}
        folder,selection=freeze_selection(self.folder,searches,summary,train,report,self.settings,manifest)
        self.assertTrue(selection['frozen_before_test']);self.assertFalse(selection['test_used_for_selection'])
        resumed=resume_selection(folder,train,report,self.settings)
        self.assertEqual(resumed['selected_model'],selection['selected_model'])
        with self.assertRaises(ValueError):resume_selection(folder,train,report,{**self.settings,'cv_folds':4})
        test_report={**report,'role':'test','session_id':'FIXTURE-TEST','feature_sha256':'fixture-test',
            'qc':{'source_sha256':'fixture-source-test'},'recording_start_at':'2026-11-11T00:00:00+08:00',
            'recording_end_at':'2026-11-11T00:10:00+08:00','_loaded_frame_sha256':frame_sha256(test)}
        evaluation=evaluate_test(folder,train,report,test,test_report)
        self.assertEqual(evaluation['selected_model'],selection['selected_model'])
        self.assertEqual(len(evaluation['metrics']),5)
        for key,result in evaluation['per_model'].items():
            self.assertEqual(result['confusion_matrix'].shape,(5,5))
            self.assertEqual(len([c for c in result['predictions'] if c.startswith('score_')]),5)
            self.assertEqual(result['per_class'].shape,(5,5))
        output=save_test_evaluation(folder,evaluation)
        self.assertTrue((output/'laporan_test.json').is_file())
        with self.assertRaises(FileExistsError):save_test_evaluation(folder,evaluation)
        duplicate=test.copy();duplicate.at[0,'window_signal_sha256']=train.iloc[0]['window_signal_sha256']
        duplicate_report={**test_report,'_loaded_frame_sha256':frame_sha256(duplicate)}
        with self.assertRaises(ValueError):evaluate_test(folder,train,report,duplicate,duplicate_report)
        changed=test.copy();changed.at[0,'label']=VALID_LABELS[1]
        with self.assertRaises(ValueError):evaluate_test(folder,train,report,changed,test_report)


if __name__=='__main__':unittest.main()
