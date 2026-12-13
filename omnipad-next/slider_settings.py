"""Calibrated hardware travel shared by all profile layers."""
import struct

def calibration(bottom,top):
    if type(bottom) is not int or type(top) is not int or not 0<=bottom<=1023 or not 0<=top<=1023:
        raise ValueError('Die Regler-Endpunkte müssen ADC-Werte von 0 bis 1023 sein.')
    if abs(top-bottom)<80:raise ValueError('Die Endpunkte liegen zu nahe zusammen. Den Regler bis zu beiden Anschlägen bewegen.')
    return {'minimum':min(bottom,top),'maximum':max(bottom,top),'reverse':top>bottom}

def validate_calibration(config):
    if (not isinstance(config,dict) or type(config.get('minimum')) is not int or type(config.get('maximum')) is not int or
        not 0<=config['minimum']<config['maximum']<=1023 or config['maximum']-config['minimum']<80 or type(config.get('reverse')) is not bool):
        raise ValueError('Ungültige Reglerkalibrierung.')

def apply_calibration(project,profile):
    from pad_profile import LAYER_SIZE,SLIDER_OFFSET
    config=project.get('slider_calibration')
    if config is not None:
        validate_calibration(config)
        for i in range(profile[4]):
            start=8+i*LAYER_SIZE+SLIDER_OFFSET
            profile[start+1]=int(config['reverse'])
            struct.pack_into('<HH',profile,start+8,config['minimum'],config['maximum'])
    return profile
