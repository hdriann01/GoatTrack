"""Synthetic boundary/clock fixtures only; no real notebooks or ML training."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from goattrack_core import AXES, fnv1a_file
from goattrack_dataset import (load_capture, write_json, sha256_file, load_session,
    annotation_grid, load_annotations, ensure_annotation_file, build_features, export_preparation)
from goattrack_combined import (audit_combined, load_combined_sync, verify_export_sources)
from goattrack_core import VALID_LABELS
from goattrack_model import load_export


class CombinedTest(unittest.TestCase):
    def setUp(self):
        temp_root=(ROOT/'tests/_tmp').resolve();temp_root.mkdir(exist_ok=True)
        self.temp=TemporaryDirectory(prefix='combined_fixture_',dir=temp_root)
        self.root=Path(self.temp.name).resolve()
        self.assertTrue(self.root.is_relative_to(temp_root))
        self.config={'session_id':'FIXTURE-COMBINED','role':'dataset','source_kind':'real_field',
            'capture_layout':'combined','csv_path':'combined.csv','combined_profile_path':'config/profile.json',
            'goat_id':'FIXTURE-GOAT','device_id':'FIXTURE-NODE'}
        self.settings={'window_seconds':5,'target_hz':25,'overlap_fraction':0,'max_window_gap_ms':80,
                       'planned_capture_hours':.001}
        segments=[];parts=[];blocks=[]
        for number in range(2):
            rng=np.random.default_rng(number)
            raw=pd.DataFrame({'sample_index':np.arange(1,501),'timestamp_ms':np.arange(500)*40})
            for axis in AXES:raw[axis]=rng.normal(size=500)
            source=self.root/f'source_{number}.csv';raw.to_csv(source,index=False)
            fnv=fnv1a_file(source)
            meta={'firmware':'GoatTrack_Logger_10H_Offline_v4','state':'COMPLETE','device_id':'FIXTURE-NODE',
                'time_source':'esp_timer_since_boot','time_valid':'false','calendar_time_available':'false',
                'samples_read':500,'samples_written':500,'expected_bytes':source.stat().st_size,
                'expected_fnv1a32':fnv,'first_sample_ms':0,'last_sample_ms':19960,
                'write_error':'false','capture_error':'false','acc_units':'g','gyro_units':'deg/s',
                'storage_verified':'true','reread_rows':500,'reread_bytes':source.stat().st_size,'reread_fnv1a32':fnv}
            source.with_name(source.stem+'_META.txt').write_text('\n'.join(f'{k}={v}' for k,v in meta.items()))
            start=number*500+1;offset=number*20000
            segments.append({'source_csv':str(source),'source_sha256':sha256_file(source),'rows':500,
                'timestamp_offset_ms':offset,'merged_first_sample_index':start,'merged_last_sample_index':start+499,
                'merged_first_timestamp_ms':offset,'merged_last_timestamp_ms':offset+19960})
            transformed=raw.copy();transformed.sample_index+=number*500;transformed.timestamp_ms+=offset;parts.append(transformed)
            blocks.append({'block_id':f'B0{number+1}','video_path':'','video_offset_s':number*20,
                'manual_video_reference':f'TEMPORARY SYNTHETIC FIXTURE {number}',
                'manual_video_duration_s':20,'manual_video_reviewed':True})
        pd.concat(parts,ignore_index=True).to_csv(self.root/'combined.csv',index=False)
        write_json(self.root/'manifest.json',{'schema_version':'goattrack.concatenated_sensor.v1',
            'segments':segments,'rows':1000,'sum_source_sample_spans_s':39.92,
            'merged_sha256':sha256_file(self.root/'combined.csv')})
        self.profile={'session_id':'FIXTURE-COMBINED','manifest_path':'manifest.json','blocks':blocks}
        write_json(self.root/'config/profile.json',self.profile)
        write_json(self.root/'config/sesi.json',self.config)
        marker_rows=[]
        for n in range(2):
            for name,local,role in [('awal',0,'anchor'),('check',10,'check'),('akhir',19.96,'anchor')]:
                marker_rows.append({'session_id':'FIXTURE-COMBINED','block_id':f'B0{n+1}',
                    'marker_id':name,'sensor_timestamp_ms':round((n*20+local)*1000),
                    'video_time_s':n*20+local,'role':role})
        self.marker=self.root/'markers.csv';pd.DataFrame(marker_rows).to_csv(self.marker,index=False)
        self.data,self.qc,_=load_capture(self.root/'combined.csv',self.settings)

    def tearDown(self):
        self.assertTrue(self.root.is_relative_to((ROOT/'tests/_tmp').resolve()))
        self.temp.cleanup()

    def mapped(self):
        data,sync,table,signature=load_combined_sync(self.root,self.config,self.data,self.marker)
        self.qc['video_signature']=signature
        return data,sync,table,signature

    def test_external_video_mapping_and_single_identity(self):
        config,paths=load_session(self.root)
        self.assertEqual(config['session_id'],'FIXTURE-COMBINED');self.assertIsNone(paths['video_path'])
        data,sync,table,signature=self.mapped()
        self.assertFalse(sync['preview_only']);self.assertEqual(len(sync['parts']),2)
        self.assertTrue(np.allclose(data.video_time_s,data.sensor_time_s))
        self.assertTrue(all(s['inspected_by_program'] is False for s in signature['items']))
        grid=annotation_grid(data,sync,self.config['session_id'])
        self.assertEqual(set(grid.session_id),{'FIXTURE-COMBINED'})
        self.assertFalse(grid.window_id.duplicated().any())

    def test_missing_external_video_blocks_export(self):
        self.profile['blocks'][1]['manual_video_reviewed']=False
        write_json(self.root/'config/profile.json',self.profile)
        data,sync,_,_=self.mapped()
        self.assertTrue(sync['preview_only']);self.assertEqual(len(sync['pending']),1)
        with self.assertRaisesRegex(ValueError,'belum lengkap'):
            annotation_grid(data,sync,self.config['session_id'])

    def test_offset_overlap_and_invalid_offset_rejected(self):
        self.profile['blocks'][1]['video_offset_s']=0
        write_json(self.root/'config/profile.json',self.profile)
        with self.assertRaises(ValueError):self.mapped()
        self.profile['blocks'][1]['video_offset_s']=None
        write_json(self.root/'config/profile.json',self.profile)
        _,sync,_,_=self.mapped()
        self.assertTrue(sync['preview_only'])

    def test_extension_preserves_existing_and_blank_notes(self):
        data,sync,_,signature=self.mapped()
        grid=annotation_grid(data,sync,self.config['session_id'])
        old=grid.iloc[:2].copy();old['label']='Berjalan';old['reviewed']='True';old['notes']=''
        path=self.root/'anotasi.csv';old.to_csv(path,index=False)
        context={'source_csv_sha256':self.qc['source_sha256'],'capture_layout':'combined',
                 'session_id':self.config['session_id'],'video_signature':signature}
        current,_=ensure_annotation_file(path,grid,context)
        self.assertEqual(len(current),len(grid))
        self.assertEqual(current.label.tolist()[:2],['Berjalan','Berjalan'])
        self.assertTrue(current.notes.eq('').all())
        self.assertTrue(current.loc[2:,'reviewed'].eq('False').all())
        changed={**context,'source_csv_sha256':'changed'}
        with self.assertRaises(ValueError):ensure_annotation_file(path,grid,changed)

    def test_feature_boundary_and_reused_episode(self):
        data,sync,_,_=self.mapped();grid=annotation_grid(data,sync,self.config['session_id'])
        grid['label']='Berjalan';grid['episode_id']=[f'EP{i}' for i in range(len(grid))]
        grid['episode_refs']=grid.episode_id.map(lambda value:json.dumps([value]));grid['reviewed']='True'
        path=self.root/'anotasi.csv';grid.to_csv(path,index=False)
        ann=load_annotations(path,grid)
        extra=ann.iloc[[0]].copy();extra['window_id']='W999999';extra['start_s']=18;extra['end_s']=23
        ann=pd.concat([ann,extra],ignore_index=True)
        features,rejected=build_features(data,ann,sync,self.config,self.settings)
        self.assertGreater(len(features),0)
        self.assertFalse(((features.first_sample_index<=500)&(features.last_sample_index>500)).any())
        self.assertIn('melintasi_atau_di_luar_batas_rekaman',rejected.reason.tolist())
        ann=ann.iloc[:-1].copy();ann['episode_id']='REUSED';ann['episode_refs']='["REUSED"]'
        with self.assertRaisesRegex(ValueError,'ID episode'):
            build_features(data,ann,sync,self.config,self.settings)

    def test_audit_binding_and_metadata_tamper(self):
        audit=audit_combined(self.root,self.config,self.data,self.qc,self.settings,self.root/'proof.json')
        self.assertTrue(audit['accepted'])
        data,sync,_,_=self.mapped()
        verify_export_sources(self.root,self.config,self.qc,audit,sync)
        meta=Path(audit['sources'][1]['meta_path']);meta.write_text(meta.read_text()+'\nchanged=true\n')
        with self.assertRaisesRegex(ValueError,'sumber berubah'):
            verify_export_sources(self.root,self.config,self.qc,audit,sync)

    def test_export_load_one_identity_and_boundary_guard(self):
        audit=audit_combined(self.root,self.config,self.data,self.qc,self.settings,self.root/'proof.json')
        data,sync,table,_=self.mapped()
        grid=annotation_grid(data,sync,self.config['session_id'])
        grid['label']=[VALID_LABELS[i%5] for i in range(len(grid))]
        grid['episode_id']=[f'EP{i:03d}' for i in range(len(grid))]
        grid['episode_refs']=grid.episode_id.map(lambda v:json.dumps([v]));grid['reviewed']='True'
        path=self.root/'anotasi.csv';grid.to_csv(path,index=False)
        ann=load_annotations(path,grid)
        features,rejected=build_features(data,ann,sync,self.config,self.settings)
        destination=export_preparation(self.root,self.config,self.settings,
            {'csv_path':self.root/'combined.csv','video_path':None},self.qc,audit,sync,table,ann,features,rejected,[])
        loaded,report=load_export(destination)
        self.assertEqual(set(loaded.session_id),{'FIXTURE-COMBINED'})
        self.assertEqual(report['capture_layout'],'combined')
        self.assertFalse(report['continuous_capture'])
        # Correct hashes alone must not let a window cross a capture boundary.
        frame=pd.read_csv(destination/'fitur_window.csv')
        frame.loc[0,'first_sample_index']=450;frame.loc[0,'last_sample_index']=574
        frame.to_csv(destination/'fitur_window.csv',index=False)
        report.pop('_loaded_frame_sha256')
        report['feature_sha256']=sha256_file(destination/'fitur_window.csv')
        write_json(destination/'qc_dan_metadata.json',report)
        with self.assertRaisesRegex(ValueError,'melintasi batas'):
            load_export(destination)


if __name__=='__main__':unittest.main()
